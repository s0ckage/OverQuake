// SPDX-License-Identifier: GPL-2.0-or-later
// Adapted from OpenVampArena ova_gib_support.inc.
#include "../qcommon/qfiles.h"
/* The renderer reports the authored animation envelope. It is suitable for
 * the flight broad phase, but has empty space beneath many poses. Cache the
 * vertices of the registered gore MD3s for exact contact during settling.
 * Extra or replacement models without this layout keep the ordinary hull. */
#define OVA_GIB_MESH_COUNT 9
#define OVA_GIB_MESH_FRAMES 32
#define OVA_GIB_MESH_VERTICES 48

typedef struct {
    qhandle_t model;
    int frames, vertices;
    short points[OVA_GIB_MESH_FRAMES][OVA_GIB_MESH_VERTICES][3];
} ovaGibMesh_t;

static ovaGibMesh_t ovaGibMeshes[OVA_GIB_MESH_COUNT];

static qhandle_t OVA_RegisterGibModel(const char *path) {
    static union {
        md3Header_t align;
        byte bytes[16384];
    } data;
    const qhandle_t model = trap_R_RegisterModel(path);
    const md3Header_t *header;
    const md3Surface_t *surface;
    const md3XyzNormal_t *points;
    ovaGibMesh_t *mesh = NULL;
    fileHandle_t file;
    int i, frame, vertex, axis, size, offset, end, xyz, frames, vertices;

    if (!model) return model;
    for (i = 0; i < OVA_GIB_MESH_COUNT; ++i) {
        if (ovaGibMeshes[i].model == model) return model;
        if (!mesh && !ovaGibMeshes[i].model) mesh = &ovaGibMeshes[i];
    }
    if (!mesh) return model;
    size = trap_FS_FOpenFile(path, &file, FS_READ);
    if (!file) return model;
    if (size < (int)sizeof(*header) || size > (int)sizeof(data.bytes)) {
        trap_FS_FCloseFile(file);
        return model;
    }
    trap_FS_Read(data.bytes, size, file);
    trap_FS_FCloseFile(file);
    header = &data.align;
    if (LittleLong(header->ident) != MD3_IDENT || LittleLong(header->version) != MD3_VERSION ||
        LittleLong(header->numSurfaces) != 1) return model;
    offset = LittleLong(header->ofsSurfaces);
    if (offset < (int)sizeof(*header) || offset > size - (int)sizeof(*surface) || (offset & 3)) return model;
    surface = (const md3Surface_t *)(data.bytes + offset);
    frames = LittleLong(surface->numFrames);
    vertices = LittleLong(surface->numVerts);
    end = LittleLong(surface->ofsEnd);
    xyz = LittleLong(surface->ofsXyzNormals);
    if (frames < 1 || frames > OVA_GIB_MESH_FRAMES || frames != LittleLong(header->numFrames) ||
        vertices < 3 || vertices > OVA_GIB_MESH_VERTICES ||
        end < (int)sizeof(*surface) || end > size - offset ||
        xyz < (int)sizeof(*surface) || (xyz & 1) ||
        xyz > end - frames * vertices * (int)sizeof(*points)) return model;
    points = (const md3XyzNormal_t *)(data.bytes + offset + xyz);
    for (frame = 0; frame < frames; ++frame) {
        for (vertex = 0; vertex < vertices; ++vertex) {
            for (axis = 0; axis < 3; ++axis)
                mesh->points[frame][vertex][axis] = LittleShort(points[vertex].xyz[axis]);
        }
        points += vertices;
    }
    mesh->frames = frames;
    mesh->vertices = vertices;
    mesh->model = model;
    return model;
}

// Project the same two vertex frames as the renderer onto the support normal.
static float OQ_Depth(int slot,const refEntity_t *pose,const vec3_t normal) {
    const ovaGibMesh_t *mesh=&ovaGibMeshes[slot];
    vec3_t direction;
    float low=0;
    if(mesh->model!=pose->hModel || mesh->frames!=32)return 0;
    for(int j=0;j<3;j++)direction[j]=DotProduct(pose->axis[j],normal)*MD3_XYZ_SCALE;
    for(int i=0;i<mesh->vertices;i++){
        float a=DotProduct(mesh->points[pose->oldframe][i],direction);
        float b=DotProduct(mesh->points[pose->frame][i],direction);
        float depth=b+(a-b)*pose->backlerp;
        if(depth<low)low=depth;
    }
    return -low;
}
