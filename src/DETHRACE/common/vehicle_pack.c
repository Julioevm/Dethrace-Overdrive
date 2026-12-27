#include "vehicle_pack.h"
#include "graphics.h"
#include "harness/config.h"
#include <SDL3/SDL.h>
#include <string.h>

// The original assets use DOS filenames, with mixed case inside PIX containers.
static int AssetStem(char stem[64], const char* name) {
    int i = 0;
    if (!name) {
        return 0;
    }
    while (name[i] && name[i] != '.') {
        if (i >= 63 || (!SDL_isalnum(name[i]) && !strchr("_-~", name[i]))) {
            return 0;
        }
        stem[i] = (char)SDL_toupper(name[i]);
        ++i;
    }
    stem[i] = '\0';
    return i;
}

// DHD1 files contain one byte per texel in the edition's DRRENDER palette.
// Only commit the swap after reading a complete map, before materials bind it.
static br_pixelmap* ReadMap(const char* path, br_pixelmap* original) {
    SDL_IOStream* file = SDL_IOFromFile(path, "rb");
    if (!file) {
        return original;
    }
    Sint64 length = SDL_GetIOSize(file);
    int size = length == 4 + 256*256 ? 256 : length == 4 + 1024*1024 ? 1024 : 0;
    char magic[4];
    if (!size || SDL_ReadIO(file, magic, 4) != 4 || memcmp(magic, "DHD1", 4)) {
        SDL_CloseIO(file);
        return original;
    }
    br_pixelmap* map = BrPixelmapAllocate(BR_PMT_INDEX_8, size, size, NULL, 0);
    size_t bytes = (size_t)size * size;
    if (!map || map->row_bytes != size || SDL_ReadIO(file, map->pixels, bytes) != bytes) {
        SDL_CloseIO(file);
        if (map) {
            BrPixelmapFree(map);
        }
        return original;
    }
    SDL_CloseIO(file);
    map->identifier = BrResStrDup(map, original->identifier);
    // The replacement is loaded after PurifiedPixelmap. It is already
    // power-of-two and uses the same palette as the original vehicle.
    if (harness_game_config.renderer == eRendererOpenGL) {
        map->map = gRender_palette;
    }
    BrMapRemove(original);
    BrMapAdd(map);
    BrPixelmapFree(original);
    return map;
}

void LoadVehiclePack(const char* car_name, tBrender_storage* storage, int first_map) {
    char car[64], texture[64], path[2048];
    if (!harness_game_config.display.hd_vehicle_textures || harness_game_config.emulate_3dfx
        || !AssetStem(car, car_name)) {
        return;
    }
    const char* root = SDL_GetBasePath();
    if (!root || (harness_game_info.mode != eGame_splatpack && harness_game_info.mode != eGame_carmageddon)) {
        return;
    }
    const char* edition = harness_game_info.mode == eGame_splatpack ? "Splat Pack" : "Carmageddon";
    for (int i = first_map; i < storage->pixelmaps_count; ++i) {
        br_pixelmap* pm = storage->pixelmaps[i];
        if (!pm || pm->type != BR_PMT_INDEX_8 || !AssetStem(texture, pm->identifier)) {
            continue;
        }
        int n = SDL_snprintf(path, sizeof(path), "%stexture-packs/HD/%s/%s/%s.idx", root, edition, car, texture);
        if (n > 0 && (size_t)n < sizeof(path)) {
            storage->pixelmaps[i] = ReadMap(path, pm);
        }
    }
}
