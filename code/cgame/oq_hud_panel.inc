/* HUD panel. Screen edges and magnets use framebuffer pixels, the document keeps QL coordinates. */
#define OQ_ROWS 7
#define OQ_PANEL_W 202
enum {B_DOCK=1,B_MIN,B_GRID,B_MAGNET,B_LABEL,B_SAMPLE,B_HIDDEN,B_SELECT,B_VIS,B_PAGE,
      B_SCALE,B_TEXT,B_FIELD,B_ANCHOR,B_ALIGN,B_UNDO,B_RESET,B_REVERT,B_SAVE,B_DONE,
      B_EXIT,B_APPLY,B_CANCEL,B_STYLE,B_FINE,B_ORIGIN,B_LAYER,B_BLOCK,B_MORE,B_OPTION,B_AIM,B_MODE};
typedef struct {float x,y,w,h;int op,arg;} oqHit_t;
static oqHit_t oqHits[80];
static vec4_t oqSurface={.034f,.056f,.092f,.985f},oqTile={.104f,.145f,.205f,1},
    oqHot={.215f,.329f,.421f,1},oqSel={.63f,.192f,.082f,1},oqAccent={1,.49f,.31f,1},
    oqSub={.67f,.78f,.86f,1},oqOn={.12f,.31f,.33f,1},oqBright={.5f,.97f,.91f,1};

static void OQ_Near(float delta,float *best){
    if(fabsf(delta)<fabsf(*best))*best=delta;
}
static void OQ_SnapRect(float *r,float sx){
    float p[4],scale[2]={sx,cgs.screenYScale},sz[2]={cgs.glconfig.vidWidth,cgs.glconfig.vidHeight};
    float range=4.5f*scale[1];
    CG_HudEdit_PixelRect(&he.items[he.selected],p);
    const rectDef_t *old=&he.items[he.selected].item->window.rectClient;
    if(he.drag==1)p[0]+=(r[0]-old->x)*sx;
    else p[0]+=(he.dragRect.x-old->x+(old->w-he.dragRect.w)*OQ_Pivot(&he.items[he.selected]))*sx;
    p[1]+=(r[1]-old->y)*scale[1];
    p[2]=r[2]*sx;p[3]=r[3]*scale[1];
    for(int a=0;a<2;a++){
        int b=1-a;
        float best=range;
        if(he.drag==1){
            OQ_Near(-p[a],&best);
            OQ_Near((sz[a]-p[a+2])*.5f-p[a],&best);
        }
        OQ_Near(sz[a]-p[a]-p[a+2],&best);
        for(int i=0;i<he.numItems;i++){
            float target[4];
            if(i==he.selected || !he.items[i].shown)continue;
            CG_HudEdit_PixelRect(&he.items[i],target);
            if(target[2]<1||target[3]<1||target[2]*target[3]>sz[0]*sz[1]*.35f)continue;
            if(target[b]+target[2+b]<=p[b] || target[b]>=p[b]+p[b+2])continue;
            if(he.drag==1)OQ_Near(target[a]+target[a+2]-p[a],&best);
            OQ_Near(target[a]-p[a]-p[a+2],&best);
        }
        if(best!=range)r[a+(he.drag==1?0:2)]+=best/scale[a];
        r[2+a]=MAX(1,r[2+a]);
    }
}
static float OQ_Left(void){
    float s,o;CG_HudEdit_Transform(WIDESCREEN_CENTER,&s,&o);return -o/s;
}
static float OQ_X(void){return oqDockLeft?OQ_Left()+5:635-OQ_Left()-OQ_PANEL_W;}
static qboolean OQ_Inside(float x,float y,float w,float h){
    float s,o;CG_HudEdit_Transform(WIDESCREEN_CENTER,&s,&o);
    float mx=(he.mouseX-o)/s,my=he.mouseY/cgs.screenYScale;
    return mx>=x && mx<x+w && my>=y && my<y+h;
}
static qboolean OQ_PanelHit(void){return OQ_Inside(OQ_X(),5,OQ_PANEL_W,oqMini?25:470);}
static void OQ_Visibility(int i,int hide){
    if(i<0 || i>=he.numItems)return;
    if(he.items[i].locked){CG_HudEdit_Status("Included file is read-only");return;}
    float v=!hide;
    CG_HudEdit_Change(i,HEK_VISIBLE,&v);
    if(hide){he.showHidden=qfalse;if(he.selected==i)he.selected=-1;}
    else he.selected=i;
    CG_HudEdit_Status(hide?"Hidden. Select Show to restore.":"Visible when game conditions match");
}
static void OQ_Scroll(int delta){
    oqFirst=MAX(0,MIN(he.numItems-OQ_ROWS,oqFirst+delta));
}
static void OQ_Click(int op,int arg){
    int sel=he.selected;
    if(op==B_APPLY){CG_HudEdit_KeyEvent(K_ENTER,qtrue);return;}
    oqField=0;
    switch(op){
    case B_MORE:oqPopup=0;oqPage=arg;return;
    case B_AIM:Live_ChangeAim(abs(arg)-1,arg>0?1:-1);return;
    case B_OPTION:Live_Adjust(abs(arg)-1,arg>0?1:-1);return;
    case B_BLOCK:oqBlock=!oqBlock;return;
    case B_CANCEL:return;
    case B_MODE: {
        int prev=editMode;
        for(int i=0;i<he.numItems;i++)if(he.items[i].edited){
            CG_HudEdit_Status("Save or discard edits first");return;
        }
        editMode=(prev+1)%3;
        if(!CG_HudEdit_Map(qfalse)){
            editMode=prev;CG_HudEdit_Map(qfalse);
            CG_HudEdit_Status("Layout unavailable");return;
        }
        oqPage=oqFirst=oqField=0;oqLastSel=-2;oqButtonCount=0;
        CG_HudEdit_Status(editMode==1?"Free spectator":editMode==2?"Following a player":"In game");
        return;
    }
    case B_DOCK:oqDockLeft=!oqDockLeft;return;
    case B_MIN:oqMini=!oqMini;return;
    case B_MAGNET:oqMagnet=!oqMagnet;return;
    case B_LABEL:oqNames=!oqNames;return;
    case B_SAMPLE:oqPreview=!oqPreview;return;
    case B_GRID:oqGrid=oqGrid==4?8:oqGrid==8?0:4;return;
    case B_HIDDEN:he.showHidden=!he.showHidden;return;
    case B_PAGE:OQ_Scroll(arg);return;
    case B_SELECT:if(arg>=0&&arg<he.numItems)he.selected=arg;return;
    case B_VIS:if(arg>=0&&arg<he.numItems)OQ_Visibility(arg,(he.items[arg].item->window.flags&WINDOW_VISIBLE)!=0);return;
    case B_STYLE:oqAdvanced=!oqAdvanced;return;
    case B_UNDO:CG_HudEdit_Undo();return;
    case B_REVERT:OQ_RestoreHud(-1);return;
    case B_SAVE:CG_HudEdit_Save(NULL);return;
    case B_DONE:CG_HudEdit_KeyEvent(K_ENTER,qtrue);return;
    case B_EXIT:CG_HudEdit_Escape();return;
    }
    if(sel<0||sel>=he.numItems || he.items[sel].locked)return;
    switch(op){
    case B_LAYER:{
        float layer=Com_Clamp(-128,128,he.items[sel].item->hudLayer+arg);
        CG_HudEdit_Change(sel,HEK_LAYER,&layer);break;
    }
    case B_ORIGIN:{
        float v=(he.items[sel].item->alignment+1)%3;
        float delta=(v*.5f-OQ_Pivot(&he.items[sel]))*he.items[sel].item->window.rectClient.w;
        float r[4];CG_HudEdit_Get(sel,HEK_RECT,r);r[0]+=delta;
        CG_HudEdit_BeginUndo();CG_HudEdit_PushUndo(sel,HEK_RECT);CG_HudEdit_PushUndo(sel,HEK_ALIGN);
        CG_HudEdit_Set(sel,HEK_ALIGN,&v);CG_HudEdit_Set(sel,HEK_RECT,r);break;
    }
    case B_RESET:OQ_RestoreHud(sel);break;
    case B_FIELD:oqField=arg;oqInput[0]=0;break;
    case B_TEXT:CG_HudEdit_TextScale(sel,.01f*arg);break;
    case B_SCALE:OQ_ScaleElement(sel,arg>0);break;
    case B_ANCHOR:CG_HudEdit_SetAnchor(sel,(CG_HudEdit_Anchor(&he.items[sel])+1)%4);break;
    case B_FINE:{
        float d[4]={0};d[abs(arg)-1]=arg>0?1:-1;
        CG_HudEdit_Nudge(sel,d[0],d[1],d[2],d[3]);break;
    }
    case B_ALIGN:{
        float r[4],sx,o;
        CG_HudEdit_PixelRect(&he.items[sel],r);
        CG_HudEdit_Transform(CG_HudEdit_Anchor(&he.items[sel]),&sx,&o);
        if(arg<3)CG_HudEdit_Nudge(sel,((cgs.glconfig.vidWidth-r[2])*arg*.5f-r[0])/sx,0,0,0);
        else CG_HudEdit_Nudge(sel,0,((cgs.glconfig.vidHeight-r[3])*(arg-3)*.5f-r[1])/cgs.screenYScale,0,0);
        break;
    }
    }
}
static qboolean OQ_HudButtons(int key,qboolean down){
    if(key==K_DEL && down && !oqField){OQ_Visibility(he.selected,1);return qtrue;}
    if(key!=K_MOUSE1 && key!=K_MWHEELUP && key!=K_MWHEELDOWN)return qfalse;
    if(!OQ_PanelHit())return qfalse;
    if(!down)return qtrue;
    if(key!=K_MOUSE1){
        if(!oqMini && OQ_Inside(OQ_X(),267,OQ_PANEL_W,155))OQ_Scroll(key==K_MWHEELUP?-1:1);
        else OQ_Click(B_SCALE,key==K_MWHEELUP?1:-1);
        return qtrue;
    }
    for(int i=0;i<oqButtonCount;i++){
        oqHit_t *b=&oqHits[i];
        if(OQ_Inside(b->x,b->y,b->w,b->h)){OQ_Click(b->op,b->arg);break;}
    }
    return qtrue;
}

static const char* OQ_Name(int i){
    const char *name=he.items[i].item->window.name;
    if(name && !Q_stricmp(name,"1stplace"))return "1";
    if(name && !Q_stricmp(name,"2ndplace"))return "2";
    return name&&name[0]?name:va("Item %d",he.items[i].docItem);
}
static const char* OQ_Sample(int i){
    const char *n=OQ_Name(i);
    switch(he.items[i].item->window.ownerDraw){
    case 802:return "8";
    case 803:return "6";
    case 804:return "0:34.21";
    case 806:return "25";
    case CG_PLAYER_HEALTH:return "100";
    case CG_PLAYER_ARMOR_VALUE:return "75";
    case CG_PLAYER_AMMO_VALUE:return "23";
    }
    if(Q_stristr(n,"icon"))return "+";
    if(Q_stristr(n,"health"))return "100";
    if(!strcmp(n,"1")||!strcmp(n,"2"))return n;
    if(Q_stristr(n,"place"))return Q_stristr(n,"2nd")?"2":"1";
    if(Q_stristr(n,"chat"))return "Player: Ready?";
    if(Q_stristr(n,"obit"))return "Player  >  Rival";
    if(Q_stristr(n,"flag"))return "CTF";
    if(Q_stristr(n,"armor"))return "75";
    if(Q_stristr(n,"time")||Q_stristr(n,"clock"))return "2:45";
    if(Q_stristr(n,"ammo"))return "23";
    if(Q_stristr(n,"score"))return "8 - 6";
    if(Q_stristr(n,"speed"))return "320";
    if(Q_stristr(n,"name")||Q_stristr(n,"chat"))return "Player";
    if(Q_stristr(n,"power"))return "30";
    if(Q_stristr(n,"weapon"))return "SG";
    if(Q_stristr(n,"acc"))return "42%";
    return "";
}
static void OQ_Label(float x,float y,float w,float size,const vec4_t color,const char *s,qboolean center){
    int width=CG_DrawTextWidth(s,size,0,1);
    if(width>w && width>0)size*=w/width;
    CG_DrawText(x+(center?.5f*MAX(0,w-width):0),y,1,size,(float*)color,s,0,0,0);
}
static void OQ_Button(float x,float y,float w,const char *text,int op,int arg,int state){
    if(oqButtonCount>=ARRAY_LEN(oqHits))return;
    oqHit_t *b=&oqHits[oqButtonCount++];
    b->x=OQ_X()+7+x;b->y=y;b->w=w;b->h=15;b->op=op;b->arg=arg;
    CG_FillRect(b->x,y,w,15,OQ_Inside(b->x,y,w,15)?oqHot:state==2?oqSel:state?oqOn:oqTile);
    OQ_Label(b->x+2,y+10.7f,w-4,.19f,state==1?oqBright:heWhite,text,op!=B_SELECT);
}
static void OQ_DrawNames(void){
    float sx,bias,sy=cgs.screenYScale,boxes[128][4];
    int count=0;
    CG_HudEdit_Transform(WIDESCREEN_CENTER,&sx,&bias);
    for(int k=-2;k<he.numItems && count<128;k++){
        int i=k==-2?he.selected:k==-1?he.hover:k;
        qboolean focus=k<0;
        if(i<0 || (k>=-1 && i==he.selected) || (k>=0 && i==he.hover))continue;
        if(!focus && !CG_HudEdit_Pickable(i))continue;
        float r[4];CG_HudEdit_PixelRect(&he.items[i],r);
        float x=(r[0]-bias)/sx,y=r[1]/sy,w=r[2]/sx,h=r[3]/sy;
        if(w<1||h<1||y+h<0||y>480)continue;
        if(i==he.selected && count<126){boxes[count][0]=x;boxes[count][1]=y;boxes[count][2]=x+w;boxes[count++][3]=y+h;}
        if(oqPreview && Q_stristr(OQ_Name(i),"chat") && w>45 && h>=15){
            OQ_Label(x+4,y+h-14,w-8,.22f,oqBright,"Player: Ready?",qfalse);
            OQ_Label(x+4,y+h-3,w-8,.22f,heWhite,"Team: On my way",qfalse);
        }else if(oqPreview && *OQ_Sample(i) && (i==he.selected || !he.items[i].shown) && w>9 && h>7 && w*h<12000){
            CG_FillRect(x+1,y+1,w-2,h-2,oqSurface);
            OQ_Label(x+2,y+h*.65f,w-4,MIN(.44f,h*.018f),oqBright,OQ_Sample(i),qtrue);
        }
        if(!oqNames || (!focus && !strcmp(OQ_Name(i),"1")))continue;
        char tag[96];
        Com_sprintf(tag,sizeof(tag),"%.24s  %gx%g",OQ_Name(i),floorf(he.items[i].item->window.rectClient.w+.5f),floorf(he.items[i].item->window.rectClient.h+.5f));
        float tw=MIN(143,CG_DrawTextWidth(tag,.16f,0,1)+7);
        x=Com_Clamp(OQ_Left(),640-OQ_Left()-tw,x);
        float ty=y<12?MIN(468,y+h+1):y-11;
        if(x+tw>OQ_X() && x<OQ_X()+OQ_PANEL_W && ty<(oqMini?30:475))
            x=oqDockLeft?OQ_X()+OQ_PANEL_W+2:OQ_X()-tw-2;
        for(int j=0;j<count;j++){
            if(x+tw>boxes[j][0] && x<boxes[j][2] && ty+11>boxes[j][1] && ty<boxes[j][3]){
                ty=-30;break;
            }
        }
        if(ty<0)continue;
        boxes[count][0]=x;boxes[count][1]=ty;boxes[count][2]=x+tw;boxes[count++][3]=ty+11;
        CG_FillRect(x,ty,tw,11,focus?oqSel:oqSurface);
        OQ_Label(x+3,ty+8,tw-6,.16f,focus?heWhite:oqSub,tag,qfalse);
    }
}
static void CG_HudEdit_DrawPanel(void){
    float x=OQ_X()+7;
    int sel=he.selected;
    heItem_t *e=sel>=0?&he.items[sel]:NULL;
    const char *align[]={"Left","Center X","Right","Top","Center Y","Bottom"};
    CG_SetWidescreen(WIDESCREEN_CENTER);
    oqButtonCount=0;
    OQ_DrawNames();
    CG_FillRect(x-7,5,OQ_PANEL_W,oqMini?25:470,oqSurface);
    CG_FillRect(x-7,5,OQ_PANEL_W,1.5f,oqAccent);
    OQ_Button(0,10,96,editMode==1?"Spec HUD >":editMode==2?"Follow HUD >":"Game HUD >",B_MODE,0,1);
    OQ_Button(100,10,62,oqDockLeft?"Dock right":"Dock left",B_DOCK,0,0);
    OQ_Button(165,10,23,oqMini?"+":"-",B_MIN,0,0);
    if(!oqMini && oqPage){
        OQ_Button(0,32,58,"Layout",B_MORE,0,0);
        OQ_Button(61,32,62,"Options",B_MORE,1,oqPage==1);
        OQ_Button(126,32,62,"Crosshair",B_MORE,2,oqPage==2);
        if(oqPage==1) OQ_Button(0,240,188,"Damage and healing",B_MORE,3,0);
        int y=57;
        if(oqPage==2 || oqPage==4){
            float v[A_COUNT];
            int own=Live_ReadAim(v);
            OQ_Button(0,y,18,"-",B_AIM,-1-AIM_PICK,0);
            OQ_Button(21,y,146,aimSlots[liveWeapon],B_AIM,1+AIM_PICK,own);
            OQ_Button(170,y,18,"+",B_AIM,1+AIM_PICK,0);y+=21;
            OQ_Button(0,y,188,oqPage==2?"Fill / outline colors":"Shape and opacity",B_MORE,oqPage==2?4:2,1);y+=21;
            for(int k=0;k<A_COUNT;k++)if(Live_AimVisible(k,oqPage==4,v)){
                OQ_Button(0,y,18,"-",B_AIM,-1-k,0);
                OQ_Button(21,y,146,Live_AimText(k,v),B_AIM,1+k,1);
                OQ_Button(170,y,18,"+",B_AIM,1+k,0);y+=20;
            }
            if(liveWeapon)OQ_Button(0,y,188,own?"Use global":"Using global",B_AIM,1+AIM_INHERIT,0);
        }
        for(int j=0;j<ARRAY_LEN(liveOptions);++j)if(liveOptions[j].page==oqPage){
            OQ_Button(0,y,18,"-",B_OPTION,-j-1,0);
            OQ_Button(21,y,146,Live_Text(j),B_OPTION,j+1,1);
            OQ_Button(170,y,18,"+",B_OPTION,j+1,0);y+=20;
        }
        OQ_Button(0,449,73,"Discard",B_EXIT,0,0);
        OQ_Button(77,449,111,"Save & close",B_DONE,0,2);
    }else if(!oqMini){
        OQ_Button(0,32,58,oqGrid?va("Grid  %d",oqGrid):"Grid off",B_GRID,0,oqGrid!=0);
        OQ_Button(61,32,60,oqMagnet?"Snap on":"Snap off",B_MAGNET,0,oqMagnet);
        OQ_Button(124,32,64,"Labels",B_LABEL,0,oqNames);
        if(e){
            rectDef_t *r=&e->item->window.rectClient;
            const char *menu=e->menu->window.name;
            OQ_Label(x,62,188,.215f,oqBright,va("%s  /  %s",menu?menu:"",OQ_Name(sel)),qfalse);
            OQ_Label(x,75,188,.18f,oqSub,va("%g x %g   |   %s   |   %s",r->w,r->h,e->locked?"Read only":e->shown?"In play":(e->item->window.flags&WINDOW_VISIBLE)?"Conditional":"Hidden",OQ_Sample(sel)),qfalse);
            if(!e->locked){
                if(!oqAdvanced){
                    const char *f[]={"X","Y","Width","Height"};
                    float values[4]={r->x,r->y,r->w,r->h};
                    for(int j=0;j<4;j++){
                        float a=(j%2)*96,b=82+(j/2)*18;
                        OQ_Button(a,b,15,"-",B_FINE,-1-j,0);
                        OQ_Button(a+17,b,58,va("%s %g",f[j],values[j]),B_FIELD,j+1,oqField==j+1);
                        OQ_Button(a+77,b,15,"+",B_FINE,1+j,0);
                    }
                    OQ_Label(x,129,188,.17f,oqSub,"ALIGN TO SCREEN",qfalse);
                    for(int j=0;j<6;j++)OQ_Button((j%3)*64,134+(j/3)*18,60,align[j],B_ALIGN,j,0);
                }else{
                    const char *f[]={"Text RGB","Fill RGB","Edge RGB","Text X","Text Y","Border"};
                    for(int j=0;j<6;j++){
                        float v[4];CG_HudEdit_Get(sel,HEK_FORECOLOR+j+(j>=3),v);
                        float a=(j%2)*96,b=82+(j/2)*18;
                        if(j<3){
                            v[3]=1;CG_FillRect(x+a,b,12,15,v);
                            OQ_Button(a+14,b,78,va("%s %02X%02X%02X",f[j],(int)(255*v[0]),(int)(255*v[1]),(int)(255*v[2])),B_FIELD,5+j,oqField==5+j);
                        }else OQ_Button(a,b,92,va("%s %g",f[j],v[0]),B_FIELD,5+j,oqField==5+j);
                    }
                    if(OQ_Number(e))OQ_Button(0,142,188,va("Number origin   %s",OQ_Pivot(e)==.5f?"Center":OQ_Pivot(e)==1?"Right":"Left"),B_ORIGIN,0,1);
                    else OQ_Label(x,149,188,.18f,oqSub,"Select a color and enter six hex digits.",qfalse);
                }
                OQ_Button(0,171,100,va("Anchor  %s",CG_HudEdit_AnchorName(CG_HudEdit_Anchor(e))),B_ANCHOR,0,0);
                OQ_Button(103,171,85,oqAdvanced?"Layout":"Style & color",B_STYLE,0,oqAdvanced);
                OQ_Button(0,189,45,"Size -",B_SCALE,-1,0);
                OQ_Button(48,189,44,"Size +",B_SCALE,1,0);
                OQ_Button(96,189,45,"Text -",B_TEXT,-1,0);
                OQ_Button(144,189,44,"Text +",B_TEXT,1,0);
                if(oqField){
                    OQ_Label(x,219,87,.21f,oqBright,va("%s_",oqInput),qfalse);
                    OQ_Button(90,208,46,"Apply",B_APPLY,0,1);
                    OQ_Button(139,208,49,"Cancel",B_CANCEL,0,0);
                }else{
                    OQ_Button(0,208,92,"Reset item",B_RESET,0,0);
                    OQ_Button(96,208,92,e->item->window.flags&WINDOW_VISIBLE?"Hide item":"Show item",B_VIS,sel,0);
                }
            }
        }else{
            OQ_Label(x,111,187,.24f,heWhite,"Select an element",qtrue);
            OQ_Label(x,130,187,.19f,oqSub,"Click a frame or a list entry below.",qtrue);
        }
        OQ_Button(0,231,57,"Samples",B_SAMPLE,0,oqPreview);
        OQ_Button(60,231,58,"Hidden",B_HIDDEN,0,he.showHidden);
        OQ_Button(121,231,67,"Options",B_MORE,1,1);
        if(e&&!e->locked){
            OQ_Button(0,394,53,"Back",B_LAYER,-1,0);
            OQ_Button(56,394,57,"Forward",B_LAYER,1,0);
            OQ_Button(116,394,72,"Drag block",B_BLOCK,0,oqBlock);
        }
        if(sel!=oqLastSel && sel>=0 && (sel<oqFirst||sel>=oqFirst+OQ_ROWS))oqFirst=sel-2;
        oqLastSel=sel;OQ_Scroll(0);
        OQ_Label(x,264,128,.19f,oqSub,va("ELEMENTS   %d-%d / %d",oqFirst+1,MIN(oqFirst+OQ_ROWS,he.numItems),he.numItems),qfalse);
        OQ_Button(133,253,26,"<",B_PAGE,-OQ_ROWS,0);
        OQ_Button(162,253,26,">",B_PAGE,OQ_ROWS,0);
        for(int j=0;j<OQ_ROWS && oqFirst+j<he.numItems;j++){
            int i=oqFirst+j;
            const char *menu=he.items[i].menu->window.name;
            qboolean on=(he.items[i].item->window.flags&WINDOW_VISIBLE)!=0;
            OQ_Button(0,272+j*17,148,va(" %d  %s / %s",i+1,menu?menu:"",OQ_Name(i)),B_SELECT,i,sel==i?2:0);
            OQ_Button(151,272+j*17,37,he.items[i].locked?"Lock":on?"Hide":"Show",B_VIS,i,!on);
        }
        OQ_Label(x,420,187,.18f,oqAccent,he.status[0] && cg.time-he.statusTime<3000?he.status:cg_hudListFile,qfalse);
        OQ_Button(0,427,60,"Undo",B_UNDO,0,0);
        OQ_Button(64,427,60,"Reset all",B_REVERT,0,0);
        OQ_Button(128,427,60,"Save",B_SAVE,0,1);
        OQ_Button(0,449,73,"Discard",B_EXIT,0,0);
        OQ_Button(77,449,111,"Save & close",B_DONE,0,2);
    }
    CG_SetWidescreen(WIDESCREEN_STRETCH);
    float m=cgs.screenYScale;
    for(int j=0;j<11;j++)CG_HudEdit_Fill(he.mouseX,he.mouseY+j*m,(1+j*.63f)*m,m,oqSurface);
    for(int j=2;j<10;j++)CG_HudEdit_Fill(he.mouseX+m,he.mouseY+j*m,MAX(1,j*.63f-1)*m,m,heWhite);
}

