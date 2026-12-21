/* Some compilers retain the lightmap page and UVs but clear the chart
 * rectangle. Use only the texel centres covered by that surface. Never
 * infer an entire page or include padding from a neighbouring island. */
static int LM_ChartBounds(const dsurface_t *face, const drawVert_t *verts,
                          int numVerts, int size, int *x, int *y, int *w, int *h) {
    int first, count, i, axis;
    int lo[2] = {size, size}, hi[2] = {-1, -1};
    if (*w || *h)
        return (unsigned)*x < (unsigned)size && (unsigned)*y < (unsigned)size &&
               *w > 0 && *h > 0 && *w <= size - *x && *h <= size - *y;
    first = LittleLong(face->firstVert);
    count = LittleLong(face->numVerts);
    if (first < 0 || count < 3 || count > numVerts - first) return 0;
    for (i = 0; i < count; ++i) {
        for (axis = 0; axis < 2; ++axis) {
            float uv = LittleFloat(verts[first + i].lightmap[axis]);
            int cell;
            if (!(uv >= 0 && uv <= 1)) return 0;
            cell = (int)(uv * size);
            if (cell == size) --cell;
            if (cell < lo[axis]) lo[axis] = cell;
            if (cell > hi[axis]) hi[axis] = cell;
        }
    }
    *x = lo[0]; *y = lo[1];
    *w = hi[0] - lo[0] + 1; *h = hi[1] - lo[1] + 1;
    return 1;
}

/* Reused rectangles are common. Handle them identically regardless of BSP
 * order. Exclude ambiguous overlaps from both filter passes. */
static void LM_ClaimChart(int *chart, int stride, int x, int y, int w, int h) {
    int id = 1 + (((x * stride + y) * stride + w - 1) * stride + h - 1);
    int row, col;
    for (row = y; row < y + h; ++row) {
        for (col = x; col < x + w; ++col) {
            int *cell = chart + row * stride + col;
            *cell = *cell && *cell != id ? -1 : id;
        }
    }
}
