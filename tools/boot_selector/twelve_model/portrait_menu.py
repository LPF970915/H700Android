"""Opt-in portrait menu for ROC OS after 0.0.4. Never edit the pinned templates."""

import five_panel_menu as menu
from shared_trials import replace

# Keep the existing +/- one and two restart shortcuts from the factory group.
# A physical portrait scanout is not interchangeable with a 640x480 panel.
GROUPS = (
    ('rg35xxh', 'rg35xxplus', 'rg35xx_2025', 'rg35xxpro', 'rg35xxsp'),
    ('rg40xxv', 'rg40xxh'),
    ('rg34xxsp', 'rgsp'),
    ('rg28xx',),
    ('rg34xx',),
    ('rgcubexx',),
)
REPS = menu.representatives(GROUPS)


def portrait_native(src):
    # Use the actual initialized panel. The old simulator silently inferred the
    # orientation from dimensions, masking a missing/wrong init-hook argument.
    src = replace(src, 'unsigned bpp,unsigned xoffset,unsigned yoffset) {',
                  'unsigned bpp,unsigned xoffset,unsigned yoffset,unsigned rotation) {')
    src = replace(src, '.rotation=(width==480&&height==640)?90:0', '.rotation=rotation')
    for args, rotation in (('width,height,bpp,7,9', '0'), ('480,640,bpp,7,9', '90'),
                           ('w,h,32,7,9', 'geometry==3?90:0'), ('width,height,32,3,7', 'rotation')):
        src = replace(src, f'simulation_surface({args})', f'simulation_surface({args},{rotation})')
    src = replace(src, 'bool loading_only=false,', 'bool rotation_set=false,loading_only=false,')
    src = replace(src, '"--rotation")){if(!strcmp(value,"0"))',
                  '"--rotation")){if(rotation_set)return 2;rotation_set=true;if(!strcmp(value,"0"))')
    src = replace(src, '    if(blind&&!geometry)', '''    if (!loading_only) {
        unsigned expected = !strcmp(initial,"rg28xx") ? 90 : 0;
        if (rotation_set && rotation != expected) {
            fprintf(stderr, "rotation does not match initialized model\\n");
            return 2;
        }
        rotation = expected;
    }
    if(blind&&!geometry)''')
    # Never reinterpret a 640-wide buffer as 480-wide memory. The existing
    # failure path allows volume trials only, not a blind save or Android start.
    src = replace(src, 'if (!s->memory || (s->rotation!=0',
                  'if (s->rotation==90 && (s->width!=480 || s->height!=640)) return false;\n'
                  '    if (!s->memory || (s->rotation!=0')
    src = replace(src, '    s.memory=(uint8_t *)1;', '''    if (rotation==90) {
        fprintf(stderr, "roc-boot-selector: fb=%ux%u virtual=%ux%u offset=%u,%u "
                "stride=%u bpp=%u length=%zu rotation=%u\\n",
                s.width,s.height,s.virtual_width,s.virtual_height,s.xoffset,s.yoffset,
                s.stride,s.bpp,s.length,s.rotation);
    }
    s.memory=(uint8_t *)1;''')
    return src


def build(work):
    return menu.build(work, GROUPS, native_filter=portrait_native)
