/* Only the heaviest local rocket muzzle coating. Preserve the lighter
 * stages, other weapons and the material lighting under the deposit. */
static void R_AdjustRocketSpray(refEntity_t *entity) {
    const char *modelName;
    if (entity->reType != RT_MODEL || !entity->customShader || !entity->hModel ||
        entity->shaderRGBA[0] != 72 || entity->shaderRGBA[1] != 6 || entity->shaderRGBA[2] != 10)
        return;
    if (Q_stricmpn(R_GetShaderByHandle(entity->customShader)->name,
                   "gore/muzzle2_", sizeof("gore/muzzle2_") - 1))
        return;
    modelName = R_GetModelByHandle(entity->hModel)->name;
    if (!Q_stricmpn(modelName, "models/weapons2/rocketl/rocketl", sizeof("models/weapons2/rocketl/rocketl") - 1))
        entity->shaderRGBA[3] = (byte)((entity->shaderRGBA[3] * 3 + 2) / 4);
}
