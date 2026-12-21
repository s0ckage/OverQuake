/* Local cosmetic contacts only. Speeds are in map units per second.
 * Use the posed footprint and its peeling moment as a proxy for adhesion.
 * A shallow scrape, a heavy overhang or a violent rebound breaks the bond. */
static int OVA_AdhesionTime(float width,float height,float depth,float mass,
        float approach,float shear,float nz,float *slip) {
    float load,press,margin,stress;
    *slip=0;
    if(approach<40 || approach>700 || width<=0 || height<=0)return 0;
    load=mass*64.0f/MAX(1.0f,width*height);
    load*=1.0f+depth/MAX(1.0f,MIN(width,height));
    press=Com_Clamp(0,1,(approach-40.0f)/140.0f);
    stress=shear/(90.0f+.68f*approach)+.19f*load+
        MAX(0.0f,approach-365.0f)/345.0f;
    if(nz<-.65f)stress+=.12f*load;
    margin=.38f+.74f*press-stress;
    if(margin<=0)return 0;
    if(nz>=-.65f) {
        /* On walls, marginal holds creep under gravity before peeling. */
        *slip=Com_Clamp(0,1,.48f*load+.62f*stress-.22f*press);
        if(*slip<.22f)*slip=0;
    }
    return (int)(210.0f+2600.0f*margin/(1.0f+.65f*load));
}
/* Friction is limited by the normal impulse. Scraping at a shallow
 * angle should not cost the same speed as a head-on impact. */
static float OVA_TangentRetention(float tangent,float approach,float rebound,float mu) {
    if(tangent<=.01f)return 0;
    return Com_Clamp(0,1,1.0f-mu*(MAX(0.0f,approach)+rebound)/tangent);
}
