#include "sdl3_gamepad.h"
#include "harness/config.h"

#ifdef _WIN32
#include <windows.h>
#include <xinput.h>
#endif

static SDL_Gamepad* gamepad;
static bool has_focus;
static bool using_gamepad;
static bool has_rumble;
static unsigned int dpad_and_buttons;
static unsigned int stick_x, stick_y;
static Sint16 axes[SDL_GAMEPAD_AXIS_COUNT];
static tGamepadMenu menu;
static tGamepadMotors motors;
static float impact_peak;
static Uint64 impact_start;
static Uint64 next_rumble_update;

#ifdef _WIN32
// Some Windows systems expose an Xbox controller through XInput even when
// SDL enumerates no gamepads. Feed it through SDL's normal event and mapping path.
static SDL_JoystickID fallback_id;
static DWORD xinput_slot;
static Uint64 next_xinput_scan;

static bool SDLCALL xinput_rumble(void* userdata, Uint16 low, Uint16 high) {
    XINPUT_VIBRATION vibration = { low, high };
    (void)userdata;
    return XInputSetState(xinput_slot, &vibration) == ERROR_SUCCESS;
}

static void set_xinput_state(SDL_Joystick* joystick, const XINPUT_GAMEPAD* pad) {
    static const WORD buttons[] = {
        [SDL_GAMEPAD_BUTTON_SOUTH] = XINPUT_GAMEPAD_A,
        [SDL_GAMEPAD_BUTTON_EAST] = XINPUT_GAMEPAD_B,
        [SDL_GAMEPAD_BUTTON_WEST] = XINPUT_GAMEPAD_X,
        [SDL_GAMEPAD_BUTTON_NORTH] = XINPUT_GAMEPAD_Y,
        [SDL_GAMEPAD_BUTTON_BACK] = XINPUT_GAMEPAD_BACK,
        [SDL_GAMEPAD_BUTTON_START] = XINPUT_GAMEPAD_START,
        [SDL_GAMEPAD_BUTTON_LEFT_STICK] = XINPUT_GAMEPAD_LEFT_THUMB,
        [SDL_GAMEPAD_BUTTON_RIGHT_STICK] = XINPUT_GAMEPAD_RIGHT_THUMB,
        [SDL_GAMEPAD_BUTTON_LEFT_SHOULDER] = XINPUT_GAMEPAD_LEFT_SHOULDER,
        [SDL_GAMEPAD_BUTTON_RIGHT_SHOULDER] = XINPUT_GAMEPAD_RIGHT_SHOULDER,
        [SDL_GAMEPAD_BUTTON_DPAD_UP] = XINPUT_GAMEPAD_DPAD_UP,
        [SDL_GAMEPAD_BUTTON_DPAD_DOWN] = XINPUT_GAMEPAD_DPAD_DOWN,
        [SDL_GAMEPAD_BUTTON_DPAD_LEFT] = XINPUT_GAMEPAD_DPAD_LEFT,
        [SDL_GAMEPAD_BUTTON_DPAD_RIGHT] = XINPUT_GAMEPAD_DPAD_RIGHT,
    };
    for (int i = 0; i < SDL_arraysize(buttons); ++i) {
        SDL_SetJoystickVirtualButton(joystick, i, (pad->wButtons & buttons[i]) != 0);
    }
    SDL_SetJoystickVirtualAxis(joystick, SDL_GAMEPAD_AXIS_LEFTX, pad->sThumbLX);
    SDL_SetJoystickVirtualAxis(joystick, SDL_GAMEPAD_AXIS_LEFTY, -1 - pad->sThumbLY);
    SDL_SetJoystickVirtualAxis(joystick, SDL_GAMEPAD_AXIS_RIGHTX, pad->sThumbRX);
    SDL_SetJoystickVirtualAxis(joystick, SDL_GAMEPAD_AXIS_RIGHTY, -1 - pad->sThumbRY);
    // Virtual triggers use the full signed range, including -32768 at rest.
    SDL_SetJoystickVirtualAxis(joystick, SDL_GAMEPAD_AXIS_LEFT_TRIGGER, pad->bLeftTrigger * 257 - 32768);
    SDL_SetJoystickVirtualAxis(joystick, SDL_GAMEPAD_AXIS_RIGHT_TRIGGER, pad->bRightTrigger * 257 - 32768);
}

void SDL3_GamepadPollXInput(void) {
    XINPUT_STATE state;
    if (fallback_id) {
        if (XInputGetState(xinput_slot, &state) == ERROR_SUCCESS) {
            set_xinput_state(SDL_GetGamepadJoystick(gamepad), &state.Gamepad);
        } else {
            SDL3_GamepadClose();
        }
        return;
    }
    if (gamepad || !SDL_WasInit(SDL_INIT_GAMEPAD) || !SDL_GetHintBoolean(SDL_HINT_XINPUT_ENABLED, true)
        || SDL_GetTicks() < next_xinput_scan) {
        return;
    }
    next_xinput_scan = SDL_GetTicks() + 1000;
    for (DWORD slot = 0; slot < XUSER_MAX_COUNT; ++slot) {
        if (XInputGetState(slot, &state) != ERROR_SUCCESS) {
            continue;
        }
        SDL_VirtualJoystickDesc desc;
        SDL_INIT_INTERFACE(&desc);
        desc.type = SDL_JOYSTICK_TYPE_GAMEPAD;
        desc.name = "Xbox Controller (XInput)";
        desc.naxes = SDL_GAMEPAD_AXIS_COUNT;
        desc.nbuttons = SDL_GAMEPAD_BUTTON_DPAD_RIGHT + 1;
        desc.Rumble = xinput_rumble;
        xinput_slot = slot;
        fallback_id = SDL_AttachVirtualJoystick(&desc);
        if (fallback_id) {
            SDL3_GamepadRefresh();
        }
        return;
    }
}
#endif

static unsigned int menu_button(SDL_GamepadButton button) {
    switch (button) {
    case SDL_GAMEPAD_BUTTON_DPAD_UP: return kMenuUp;
    case SDL_GAMEPAD_BUTTON_DPAD_DOWN: return kMenuDown;
    case SDL_GAMEPAD_BUTTON_DPAD_LEFT: return kMenuLeft;
    case SDL_GAMEPAD_BUTTON_DPAD_RIGHT: return kMenuRight;
    case SDL_GAMEPAD_BUTTON_SOUTH: return kMenuConfirm;
    case SDL_GAMEPAD_BUTTON_EAST: return kMenuBack;
    case SDL_GAMEPAD_BUTTON_START: return kMenuPause;
    default: return 0;
    }
}

static unsigned int stick_direction(Sint16 value, unsigned int direction, unsigned int negative, unsigned int positive) {
    if (value <= -(direction == negative ? 11000 : 16000)) {
        return negative;
    }
    if (value >= (direction == positive ? 11000 : 16000)) {
        return positive;
    }
    return 0;
}

static unsigned int menu_controls(void) {
    unsigned int direction = dpad_and_buttons & kMenuDirections;
    return (dpad_and_buttons & kMenuButtons) | (direction ? direction : stick_x | stick_y);
}

static void reset_menu(void) {
    dpad_and_buttons = 0;
    stick_x = stick_y = 0;
    SDL_zeroa(axes);
    if (gamepad) {
        for (int i = 0; i < SDL_GAMEPAD_BUTTON_COUNT; ++i) {
            unsigned int bit = menu_button((SDL_GamepadButton)i);
            if (bit && SDL_GetGamepadButton(gamepad, (SDL_GamepadButton)i)) {
                dpad_and_buttons |= bit;
            }
        }
        for (int i = 0; i < SDL_GAMEPAD_AXIS_COUNT; ++i) {
            axes[i] = SDL_GetGamepadAxis(gamepad, (SDL_GamepadAxis)i);
        }
        stick_x = stick_direction(axes[SDL_GAMEPAD_AXIS_LEFTX], 0, kMenuLeft, kMenuRight);
        stick_y = stick_direction(axes[SDL_GAMEPAD_AXIS_LEFTY], 0, kMenuUp, kMenuDown);
    }
    GamepadMenuReset(&menu, menu_controls());
}

static void stop_rumble(void) {
    if (gamepad && (motors.low || motors.high)) {
        SDL_RumbleGamepad(gamepad, 0, 0, 0);
    }
    SDL_zero(motors);
    impact_peak = 0.f;
    next_rumble_update = 0;
}

void SDL3_GamepadClose(void) {
    stop_rumble();
    if (gamepad) {
        SDL_CloseGamepad(gamepad);
        gamepad = NULL;
    }
#ifdef _WIN32
    if (fallback_id) {
        SDL_DetachVirtualJoystick(fallback_id);
        fallback_id = 0;
    }
    next_xinput_scan = 0;
#endif
    using_gamepad = false;
    has_rumble = false;
    reset_menu();
}

void SDL3_GamepadRefresh(void) {
    if (gamepad && SDL_GamepadConnected(gamepad)) {
        return;
    }
    if (gamepad) {
        SDL3_GamepadClose();
    }
    int count;
    SDL_JoystickID* ids = SDL_GetGamepads(&count);
    for (int i = 0; ids && i < count && !gamepad; ++i) {
        gamepad = SDL_OpenGamepad(ids[i]);
    }
    SDL_free(ids);
    if (gamepad) {
        has_rumble = SDL_GetBooleanProperty(SDL_GetGamepadProperties(gamepad), SDL_PROP_GAMEPAD_CAP_RUMBLE_BOOLEAN, false);
        reset_menu();
#ifdef _WIN32
        if (fallback_id && SDL_GetGamepadID(gamepad) != fallback_id) {
            SDL_DetachVirtualJoystick(fallback_id);
            fallback_id = 0;
        }
    } else if (fallback_id) {
        SDL3_GamepadClose();
#endif
    }
}

void SDL3_GamepadFocus(bool focused) {
    has_focus = focused;
    if (!focused) {
        stop_rumble();
    }
    reset_menu();
}

void SDL3_GamepadKeyboardOrMouseUsed(void) {
    if (using_gamepad) {
        using_gamepad = false;
        GamepadMenuReset(&menu, menu_controls());
        stop_rumble();
    }
}

void SDL3_GamepadEvent(const SDL_Event* event) {
    unsigned int previous = menu_controls();
    bool driving_input = false;
    if (!gamepad || !has_focus) {
        return;
    }
    SDL_JoystickID id = SDL_GetGamepadID(gamepad);
    if (event->type == SDL_EVENT_GAMEPAD_AXIS_MOTION) {
        int axis = event->gaxis.axis;
        if (event->gaxis.which != id || axis >= SDL_GAMEPAD_AXIS_COUNT) {
            return;
        }
        Sint16 value = event->gaxis.value;
        driving_input = (SDL_abs(value) >= 10000 && SDL_abs(axes[axis]) < 10000);
        axes[axis] = value;
        if (axis == SDL_GAMEPAD_AXIS_LEFTX) {
            stick_x = stick_direction(value, stick_x, kMenuLeft, kMenuRight);
        } else if (axis == SDL_GAMEPAD_AXIS_LEFTY) {
            stick_y = stick_direction(value, stick_y, kMenuUp, kMenuDown);
        }
    } else {
        if (event->gbutton.which != id) {
            return;
        }
        unsigned int bit = menu_button((SDL_GamepadButton)event->gbutton.button);
        if (event->type == SDL_EVENT_GAMEPAD_BUTTON_DOWN) {
            dpad_and_buttons |= bit;
            driving_input = true;
        } else {
            dpad_and_buttons &= ~bit;
        }
    }
    unsigned int held = menu_controls();
    if ((harness_game_config.controller_navigation && (held & ~previous))
        || (harness_game_config.modern_handling && driving_input)) {
        using_gamepad = true;
    }
    GamepadMenuUpdate(&menu, held, (unsigned int)SDL_GetTicks());
}

static int read_drive_input(tDriveInput input) {
    switch (input) {
    case kUnbound: return 0;
    case kLeftX: return SDL_GetGamepadAxis(gamepad, SDL_GAMEPAD_AXIS_LEFTX);
    case kRightX: return SDL_GetGamepadAxis(gamepad, SDL_GAMEPAD_AXIS_RIGHTX);
    case kLeftTrigger: return SDL_GetGamepadAxis(gamepad, SDL_GAMEPAD_AXIS_LEFT_TRIGGER);
    case kRightTrigger: return SDL_GetGamepadAxis(gamepad, SDL_GAMEPAD_AXIS_RIGHT_TRIGGER);
    default: return SDL_GetGamepadButton(gamepad, (SDL_GamepadButton)input) ? 32767 : 0;
    }
}

static void get_drive_input(tHarness_gamepad* state) {
    if (gamepad && has_focus) {
        GamepadPoll(&harness_game_config.bindings, read_drive_input, state);
    }
}

static unsigned int get_menu_actions(void) {
    return harness_game_config.controller_navigation ? GamepadMenuActions(&menu, (unsigned int)SDL_GetTicks()) : 0;
}

static unsigned int get_menu_held(void) {
    return harness_game_config.controller_navigation ? menu.held : 0;
}

static const char* button_label(SDL_GamepadButton button, const char* fallback) {
    switch (SDL_GetGamepadButtonLabel(gamepad, button)) {
    case SDL_GAMEPAD_BUTTON_LABEL_A: return "A";
    case SDL_GAMEPAD_BUTTON_LABEL_B: return "B";
    case SDL_GAMEPAD_BUTTON_LABEL_X: return "X";
    case SDL_GAMEPAD_BUTTON_LABEL_Y: return "Y";
    case SDL_GAMEPAD_BUTTON_LABEL_CROSS: return "CROSS";
    case SDL_GAMEPAD_BUTTON_LABEL_CIRCLE: return "CIRCLE";
    case SDL_GAMEPAD_BUTTON_LABEL_SQUARE: return "SQUARE";
    case SDL_GAMEPAD_BUTTON_LABEL_TRIANGLE: return "TRIANGLE";
    default: return fallback;
    }
}

static const char* get_menu_prompt(int confirm, int back) {
    static char prompt[64];
    if (!harness_game_config.controller_navigation) {
        return NULL;
    }
    bool pad = using_gamepad && gamepad;
    const char* accept = pad ? button_label(SDL_GAMEPAD_BUTTON_SOUTH, "BOTTOM") : "ENTER";
    const char* cancel = pad ? button_label(SDL_GAMEPAD_BUTTON_EAST, "RIGHT") : "ESC";
    SDL_snprintf(prompt, sizeof(prompt), "%s MOVE%s%s%s%s%s%s", pad ? "D-PAD/STICK" : "ARROWS",
        confirm ? "   " : "", confirm ? accept : "", confirm ? " OK" : "",
        back ? "   " : "", back ? cancel : "", back ? " BACK" : "");
    return prompt;
}

static void update_rumble(float impact, float terrain, float traction) {
    const tGamepadVibration* settings = &harness_game_config.vibration;
    if (!gamepad || !has_focus || !using_gamepad || !has_rumble) {
        stop_rumble();
        return;
    }
    Uint64 now = SDL_GetTicks();
    float previous_impact = impact_peak * SDL_max(0.f, 1.f - (float)(now - impact_start) / 160.f);
    bool new_impact = settings->impact && impact > previous_impact && impact > 0.f;
    if (new_impact) {
        impact_peak = impact;
        impact_start = now;
    }
    tGamepadMotors levels = GamepadRumbleMix(settings, new_impact ? impact : previous_impact, terrain, traction);
    if (!levels.low && !levels.high) {
        stop_rumble();
    } else if (new_impact || now >= next_rumble_update) {
        if (SDL_RumbleGamepad(gamepad, levels.low, levels.high, 100)) {
            motors = levels;
        }
        next_rumble_update = now + 40;
    }
}

void SDL3_GamepadHooks(tHarness_platform* platform) {
    platform->GetGamepadState = get_drive_input;
    platform->GetGamepadMenuActions = get_menu_actions;
    platform->GetGamepadMenuHeld = get_menu_held;
    platform->GetMenuPrompt = get_menu_prompt;
    platform->UpdateGamepadRumble = update_rumble;
    platform->StopGamepadRumble = stop_rumble;
}
