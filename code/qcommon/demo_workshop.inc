/* GPL-2.0-or-later. Local replay fallback, independent of Steam UGC.
 * No subscriptions, copying or changes to the online package list. */
typedef struct {
	int count;
	char root[24][MAX_OSPATH];
} demoLibraries_t;

static void FS_DemoRoot(demoLibraries_t *libs, const char *root) {
	char clean[MAX_OSPATH];
	size_t n;
	int i;
	if (!root || !*root || strlen(root) >= sizeof(clean) || libs->count == ARRAY_LEN(libs->root)) return;
	Q_strncpyz(clean, root, sizeof(clean));
	for (i = 0; clean[i]; ++i) if (clean[i] == '\\') clean[i] = '/';
#ifdef _WIN32
	if (!clean[0] || clean[1] != ':' || clean[2] != '/') return;
#else
	if (clean[0] != '/') return;
#endif
	n = strlen(clean);
	while (n && clean[n-1] == '/') clean[--n] = '\0';
	if (!n || n + 36 >= MAX_OSPATH || strstr(clean, "/../")) return;
	for (i = 0; i < libs->count; ++i)
		if (!FS_FilenameCompare(libs->root[i], clean)) return;
	Q_strncpyz(libs->root[libs->count++], clean, MAX_OSPATH);
}

static void FS_DemoInstall(demoLibraries_t *libs, const char *install) {
	char tmp[MAX_OSPATH], *p;
	const char *apps;
	if (!install || !*install) return;
	Q_strncpyz(tmp, install, sizeof(tmp));
	for (p = tmp; *p; ++p) if (*p == '\\') *p = '/';
	apps = Q_stristr(tmp, "/steamapps/common/");
	if (apps) {
		tmp[apps - tmp] = '\0';
		FS_DemoRoot(libs, tmp);
	}
}

static void FS_DemoLibraries(demoLibraries_t *libs) {
	char file[MAX_OSPATH], line[2*MAX_OSPATH+64], path[MAX_OSPATH];
	int i, count;
	FS_DemoInstall(libs, fs_steampath->string);
	FS_DemoInstall(libs, Sys_SteamPath());
#ifdef _WIN32
	if (getenv("ProgramFiles(x86)")) {
		Com_sprintf(path, sizeof(path), "%s/Steam", getenv("ProgramFiles(x86)"));
		FS_DemoRoot(libs, path);
	}
#else
	if (getenv("HOME")) {
		Com_sprintf(path, sizeof(path), "%s/.steam/steam", getenv("HOME"));
		FS_DemoRoot(libs, path);
		Com_sprintf(path, sizeof(path), "%s/.local/share/Steam", getenv("HOME"));
		FS_DemoRoot(libs, path);
	}
#endif
	/* Only read the known Steam roots, never a chain of nested VDFs. */
	count = libs->count;
	for (i = 0; i < count; ++i) {
		FILE *vdf;
		Com_sprintf(file, sizeof(file), "%s/steamapps/libraryfolders.vdf", libs->root[i]);
		vdf = Sys_FOpen(file, "rb");
		if (!vdf) continue;
		while (fgets(line, sizeof(line), vdf) && ftell(vdf) <= 4*1024*1024) {
			char *p = strstr(line, "\"path\"");
			size_t len = 0;
			if (!p || !(p = strchr(p + 6, '"'))) continue;
			++p;
			while (*p && *p != '"' && len+1 < sizeof(path)) {
				if (*p == '\\' && p[1] == '\\') ++p;
				path[len++] = *p++;
			}
			if (*p != '"') continue;
			path[len] = 0;
			FS_DemoRoot(libs, path);
		}
		fclose(vdf);
	}
}

/* Inspect the central directory before indexing the one matching archive. */
static qboolean FS_DemoContainsMap(const char *path) {
	unzFile file = unzOpen(path);
	unz_global_info gi;
	unz_file_info info;
	char name[MAX_ZPATH];
	unsigned long i;
	qboolean found = qfalse;
	if (!file) return qfalse;
	if (unzGetGlobalInfo(file, &gi) != UNZ_OK || gi.number_entry > 32768 ||
	    unzGoToFirstFile(file) != UNZ_OK) goto done;
	for (i = 0; i < gi.number_entry; ++i) {
		if (unzGetCurrentFileInfo(file, &info, name, sizeof(name), NULL, 0, NULL, 0) != UNZ_OK ||
		    info.size_filename >= sizeof(name) || info.size_filename != strlen(name) ||
		    info.uncompressed_size > 256u*1024u*1024u) goto done;
		if (!Q_stricmp(name, fs_demoBsp)) {
			char header[4];
			int n;
			if (found || unzOpenCurrentFile(file) != UNZ_OK) goto done;
			n = unzReadCurrentFile(file, header, sizeof(header));
			unzCloseCurrentFile(file);
			if (n != 4 || memcmp(header, "IBSP", 4)) goto done;
			found = qtrue;
		}
		if (i+1 < gi.number_entry && unzGoToNextFile(file) != UNZ_OK) goto done;
	}
	unzClose(file);
	return found;
done:
	unzClose(file);
	return qfalse;
}

static qboolean FS_DemoPreferred(const char *list, const char *id) {
	const size_t n = strlen(id);
	const char *p = list;
	while (p && (p = strstr(p, id)) != NULL) {
		if ((p == list || p[-1] == ' ') && (!p[n] || p[n] == ' ')) return qtrue;
		p += n;
	}
	return qfalse;
}

static void FS_DemoFolder(const char *root, const char *id) {
	char dir[MAX_OSPATH], path[MAX_OSPATH];
	char **packs;
	int i, count;
	if (strlen(root) + strlen(id) + 8 >= sizeof(dir)) return;
	Com_sprintf(dir, sizeof(dir), "%s/%s", root, id);
	packs = Sys_ListFiles(dir, ".pk3", NULL, &count, qfalse);
	if (!packs) return;
	qsort(packs, count, sizeof(*packs), paksort);
	for (i = count-1; i >= 0 && !fs_demoPak.pack; --i) {
		if (strlen(dir)+strlen(packs[i])+2 > sizeof(path)) continue;
		Com_sprintf(path, sizeof(path), "%s/%s", dir, packs[i]);
		if (FS_DemoContainsMap(path)) {
			fs_demoPak.pack = FS_LoadZipFile(path, packs[i]);
			if (fs_demoPak.pack)
				Com_Printf("Replay map %s loaded from local Steam Workshop item %s.\n", fs_demoBsp, id);
		}
	}
	Sys_FreeFileList(packs);
}

void FS_ClearDemoWorkshop(void) {
	if (fs_demoPak.pack) FS_FreePak(fs_demoPak.pack);
	fs_demoPak.pack = NULL;
	fs_demoBsp[0] = 0;
}

void FS_FindDemoWorkshopMap(const char *map, const char *items) {
	demoLibraries_t *libs;
	char root[MAX_OSPATH], bsp[MAX_QPATH];
	int i, pass;
	if (!map || !*map || strlen(map)+10 > sizeof(bsp) || strpbrk(map, "/\\:") ||
	    strstr(map, "..") || fs_numServerPaks || Cvar_VariableIntegerValue("fs_skipWorkshop")) {
		FS_ClearDemoWorkshop();
		return;
	}
	Com_sprintf(bsp, sizeof(bsp), "maps/%s.bsp", map);
	if (fs_demoPak.pack && !Q_stricmp(fs_demoBsp, bsp)) return;
	FS_ClearDemoWorkshop();
	if (FS_FOpenFileRead(bsp, NULL, qfalse) > 0 || !FS_HavePak00()) return;
	Q_strncpyz(fs_demoBsp, bsp, sizeof(fs_demoBsp));
	libs = Z_Malloc(sizeof(*libs));
	FS_DemoLibraries(libs);
	for (pass = items && *items ? 0 : 1; pass < 2 && !fs_demoPak.pack; ++pass) {
		for (i = 0; i < libs->count && !fs_demoPak.pack; ++i) {
			int count, j;
			char **dirs;
			Com_sprintf(root, sizeof(root), "%s/steamapps/workshop/content/282440", libs->root[i]);
			dirs = Sys_ListFiles(root, "/", NULL, &count, qfalse);
			if (!dirs) continue;
			qsort(dirs, count, sizeof(*dirs), paksort);
			for (j = 0; j < count && !fs_demoPak.pack; ++j) {
				const char *id = dirs[j];
				if (!*id || strlen(id)>20 || id[strspn(id,"0123456789")]) continue;
				if (FS_DemoPreferred(items, id) == (pass == 0)) FS_DemoFolder(root, id);
			}
			Sys_FreeFileList(dirs);
		}
	}
	Z_Free(libs);
}
