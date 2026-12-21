/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef OQ_FRAME_GRAPH_H
#define OQ_FRAME_GRAPH_H

typedef enum {
    OQ_FRAME_SCENE,
    OQ_FRAME_BLOOM,
    OQ_FRAME_CAPTURE,
    OQ_FRAME_OUTPUT,
    OQ_FRAME_NODE_COUNT
} oqFrameNode_t;

enum {
    OQ_RESOURCE_SCENE_COLOR = 1u,
    OQ_RESOURCE_SCENE_DEPTH = 2u,
    OQ_RESOURCE_BLOOM = 4u,
    OQ_RESOURCE_CAPTURE = 8u,
    OQ_RESOURCE_SWAPCHAIN = 16u
};

typedef struct {
    oqFrameNode_t node;
    unsigned reads;
    unsigned writes;
} oqFrameStep_t;

typedef struct {
    unsigned count;
    oqFrameStep_t steps[OQ_FRAME_NODE_COUNT];
} oqFramePlan_t;

static inline void OQ_FrameStep(oqFramePlan_t *plan, oqFrameNode_t node, unsigned reads, unsigned writes)
{
    oqFrameStep_t *step = &plan->steps[plan->count++];
    step->node = node;
    step->reads = reads;
    step->writes = writes;
}

/* Scene includes its depth, opaque, transparent and HUD draws in one pass.
 * The fixed order is topological. Capture and present share the same source,
 * and neither depends on the other's attachments. */
static inline void OQ_CompileFrameGraph(oqFramePlan_t *plan, int offscreen, int bloom, int capture, int present)
{
    unsigned outputReads = OQ_RESOURCE_SCENE_COLOR;
    plan->count = 0;
    OQ_FrameStep(plan, OQ_FRAME_SCENE, 0, OQ_RESOURCE_SCENE_DEPTH |
        (offscreen ? OQ_RESOURCE_SCENE_COLOR : OQ_RESOURCE_SWAPCHAIN));
    if (!offscreen || (!capture && !present))
        return;
    if (bloom) {
        OQ_FrameStep(plan, OQ_FRAME_BLOOM, OQ_RESOURCE_SCENE_COLOR, OQ_RESOURCE_BLOOM);
        outputReads |= OQ_RESOURCE_BLOOM;
    }
    if (capture)
        OQ_FrameStep(plan, OQ_FRAME_CAPTURE, outputReads, OQ_RESOURCE_CAPTURE);
    if (present)
        OQ_FrameStep(plan, OQ_FRAME_OUTPUT, outputReads, OQ_RESOURCE_SWAPCHAIN);
}

#endif
