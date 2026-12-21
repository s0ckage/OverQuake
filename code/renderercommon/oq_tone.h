/* OVA dark two-tone contrast, adapted for OQ's identity light.
 * The second stage uses a white alpha mask. Match the base stage's
 * *identityLight map once, independently of each backend's gamma pass. */
#ifndef OQ_TONE_H
#define OQ_TONE_H
static void OQ_EntityDarkTone(const unsigned char *rgba, float light, float *out) {
    float high = MAX(rgba[0], MAX(rgba[1], rgba[2])) / 255.0f;
    float scale = high < 0.12f && high > 0 ? 0.24f / high : 0.35f;
    int i;
    for (i = 0; i < 3; ++i)
        out[i] = (high > 0 ? rgba[i] / 255.0f * scale : 0.14f) * light;
    out[3] = 1.0f;
}
#endif
