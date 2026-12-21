/* SPDX-License-Identifier: GPL-2.0-or-later */
#define OQ_TRACE_CAPACITY 65536u
#define OQ_TRACE_MAX_PASSES 24u
#define OQ_TRACE_QUERIES (2u + 2u * OQ_TRACE_MAX_PASSES)

/* Stable CSV identifiers. The blur index distinguishes the ping-pong passes. */
typedef enum {
    OQ_PASS_SCENE, OQ_PASS_SCREENMAP, OQ_PASS_RESUME_SCENE,
    OQ_PASS_BLOOM_EXTRACT, OQ_PASS_BLUR, OQ_PASS_CAPTURE, OQ_PASS_OUTPUT
} oqVkPass_t;

typedef struct {
    uint64_t gpu;
    uint8_t pass, subpass;
} oqVkPassSample_t;

typedef struct {
    int64_t start;
    uint32_t cpu;
    uint32_t present;
    uint32_t draws;
    uint64_t gpu;
    qboolean valid;
    qboolean presented;
    uint32_t passCount;
    uint32_t omittedPasses;
    oqVkPassSample_t passes[OQ_TRACE_MAX_PASSES];
} oqVkSample_t;

static struct {
    VkQueryPool pool;
    uint32_t bits;
    double period;
    qboolean active;
    qboolean tracePasses;
    uint32_t count;
    oqVkSample_t slots[NUM_COMMAND_BUFFERS];
    oqVkSample_t *samples;
} oqTrace;

// The trace can outgrow the game zone. Own it only during a capture.
static void OQ_TraceRelease( void )
{
    oqTrace.active = qfalse;
    free( oqTrace.samples );
    oqTrace.samples = NULL;
    oqTrace.count = 0;
    Com_Memset( oqTrace.slots, 0, sizeof( oqTrace.slots ) );
}

static uint64_t OQ_TraceDuration( uint64_t start, uint64_t end )
{
    uint64_t delta = end - start;
    if ( oqTrace.bits < 64 )
        delta &= ( (uint64_t)1 << oqTrace.bits ) - 1;
    return (uint64_t)( delta * oqTrace.period );
}

static void OQ_TraceRetire( uint32_t index )
{
    oqVkSample_t *slot = &oqTrace.slots[index];
    uint64_t ticks[OQ_TRACE_QUERIES];
    const uint32_t count = 2 + 2 * slot->passCount;

    if ( !slot->valid )
        return;
    slot->valid = qfalse;
    if ( qvkGetQueryPoolResults( vk.device, oqTrace.pool, OQ_TRACE_QUERIES * index, count,
                                 count * sizeof(ticks[0]), ticks, sizeof(ticks[0]), VK_QUERY_RESULT_64_BIT ) == VK_SUCCESS ) {
        slot->gpu = OQ_TraceDuration( ticks[0], ticks[1] );
        for ( uint32_t i = 0; i < slot->passCount; ++i )
            slot->passes[i].gpu = OQ_TraceDuration( ticks[2 + 2 * i], ticks[3 + 2 * i] );
    }
    if ( oqTrace.count < OQ_TRACE_CAPACITY )
        oqTrace.samples[oqTrace.count++] = *slot;
}

static void OQ_TraceBeginPass( oqVkPass_t pass, uint32_t subpass )
{
    oqVkSample_t *slot = &oqTrace.slots[vk.cmd_index];
    uint32_t index = slot->passCount;
    if ( index >= OQ_TRACE_MAX_PASSES ) {
        ++slot->omittedPasses;
        return;
    }
    slot->passes[index].pass = pass;
    slot->passes[index].subpass = subpass;
    qvkCmdWriteTimestamp( vk.cmd->command_buffer, VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT,
        oqTrace.pool, OQ_TRACE_QUERIES * vk.cmd_index + 2 + 2 * index );
    ++slot->passCount;
}

static void OQ_TraceEndPass( void )
{
    const oqVkSample_t *slot = &oqTrace.slots[vk.cmd_index];
    if ( slot->passCount && !slot->omittedPasses )
        qvkCmdWriteTimestamp( vk.cmd->command_buffer, VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT,
            oqTrace.pool, OQ_TRACE_QUERIES * vk.cmd_index + 1 + 2 * slot->passCount );
}

static void OQ_TraceWritePasses( void )
{
    size_t capacity = 128u;
    for ( uint32_t i = 0; i < oqTrace.count; ++i )
        capacity += 72u * oqTrace.samples[i].passCount;
    char *csv = malloc( capacity );
    if ( !csv ) {
        ri.Printf( PRINT_WARNING, "OQ trace: insufficient memory for pass CSV\n" );
        return;
    }
    size_t length = Com_sprintf( csv, capacity, "start_us,pass_index,pass_id,subpass_id,gpu_ns,omitted_passes\n" );
    for ( uint32_t i = 0; i < oqTrace.count; ++i ) {
        const oqVkSample_t *sample = &oqTrace.samples[i];
        for ( uint32_t j = 0; j < sample->passCount; ++j ) {
            const oqVkPassSample_t *pass = &sample->passes[j];
            length += Com_sprintf( csv + length, capacity - length, "%lld,%u,%u,%u,%llu,%u\n",
                (long long)sample->start, j, pass->pass, pass->subpass,
                (unsigned long long)pass->gpu, sample->omittedPasses );
        }
    }
    ri.FS_WriteFile( "oq-vulkan-passes.csv", csv, length );
    free( csv );
}

void VK_OqTrace_f( void )
{
    const char *action = ri.Cmd_Argv( 1 );

    if ( !Q_stricmp( action, "start" ) ) {
        VkQueryPoolCreateInfo info = {0};
        if ( !oqTrace.bits || !oqTrace.period ) {
            ri.Printf( PRINT_ALL, "OQ trace: timestamps unavailable on this graphics queue\n" );
            return;
        }
        info.sType = VK_STRUCTURE_TYPE_QUERY_POOL_CREATE_INFO;
        info.queryType = VK_QUERY_TYPE_TIMESTAMP;
        info.queryCount = OQ_TRACE_QUERIES * NUM_COMMAND_BUFFERS;
        if ( !oqTrace.pool && qvkCreateQueryPool( vk.device, &info, NULL, &oqTrace.pool ) != VK_SUCCESS ) {
            ri.Printf( PRINT_ALL, "OQ trace: query pool creation failed\n" );
            return;
        }
        if ( !oqTrace.samples ) {
            oqTrace.samples = malloc( sizeof( *oqTrace.samples ) * OQ_TRACE_CAPACITY );
            if ( !oqTrace.samples ) {
                ri.Printf( PRINT_WARNING, "OQ trace: insufficient memory for capture\n" );
                return;
            }
        }
        Com_Memset( oqTrace.slots, 0, sizeof( oqTrace.slots ) );
        oqTrace.count = 0;
        oqTrace.tracePasses = !Q_stricmp( ri.Cmd_Argv( 2 ), "passes" );
        oqTrace.active = qtrue;
        ri.Printf( PRINT_ALL, "OQ trace: started\n" );
    } else if ( !Q_stricmp( action, "stop" ) && oqTrace.active ) {
        const size_t capacity = 128u * (oqTrace.count + 1u);
        char *csv = malloc( capacity );
        if ( !csv ) {
            ri.Printf( PRINT_WARNING, "OQ trace: insufficient memory for frame CSV\n" );
            OQ_TraceRelease();
            return;
        }
        size_t length;
        oqTrace.active = qfalse;
        Com_Memset( oqTrace.slots, 0, sizeof( oqTrace.slots ) );
        Q_strncpyz( csv, "start_us,cpu_record_us,gpu_ns,present_call_us,presented,draws\n", capacity );
        length = strlen( csv );
        for ( uint32_t i = 0; i < oqTrace.count; ++i ) {
            const oqVkSample_t *s = &oqTrace.samples[i];
            length += Com_sprintf( csv + length, capacity - length, "%lld,%u,%llu,%u,%u,%u\n",
                (long long)s->start, s->cpu, (unsigned long long)s->gpu, s->present,
                (unsigned)s->presented, s->draws );
        }
        ri.FS_WriteFile( "oq-vulkan-trace.csv", csv, length );
        free( csv );
        if ( oqTrace.tracePasses )
            OQ_TraceWritePasses();
        ri.Printf( PRINT_ALL, "OQ trace: %u completed samples (capacity %u)\n", oqTrace.count, OQ_TRACE_CAPACITY );
        OQ_TraceRelease();
    } else {
        ri.Printf( PRINT_ALL, "Usage: oq_vkTrace start [passes] | stop\n" );
    }
}
