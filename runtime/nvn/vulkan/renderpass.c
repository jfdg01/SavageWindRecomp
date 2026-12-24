#include <pthread.h>
#include <stdlib.h>
#include <string.h>

#include "renderpass.h"

#define RP_ATT 17
#define RP_TAB 1024
#define VIEW_BUCKETS 16384

typedef struct {
    uint32_t ncolor, samples;
    struct { VkFormat fmt; VkImageLayout layout; VkAttachmentLoadOp load, sload; VkAttachmentStoreOp store, sstore; } at[RP_ATT];
} PassKey;
typedef struct Fb {
    struct Fb *next;
    VkFramebuffer fb;
    VkRenderPass pass;
    uint32_t n, w, h, layers;
    VkImageView view[RP_ATT];
} Fb;
typedef struct View { struct View *next; VkImageView v; VkFormat fmt; uint32_t samples; } View;

static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static struct { PassKey key; VkRenderPass pass; Fb *fbs; } passes[RP_TAB];
static View *views[VIEW_BUCKETS];

static uint32_t view_bucket(VkImageView v) {
    return (uint32_t)(((uint64_t)v * 0x9E3779B97F4A7C15ull) >> 50);
}
static View *view_find(VkImageView v) {
    View *e = views[view_bucket(v)];
    while (e && e->v != v) e = e->next;
    return e;
}

VkResult rp_create_view(VkDevice dev, const VkImageViewCreateInfo *ci, const VkAllocationCallbacks *a, VkImageView *out) {
    VkResult r = vkCreateImageView(dev, ci, a, out);
    if (r != VK_SUCCESS) return r;
    View *e = malloc(sizeof *e);
    if (!e) FATAL("[vk] render passes: out of memory\n");
    pthread_mutex_lock(&lock);
    View **b = &views[view_bucket(*out)];
    *e = (View){*b, *out, ci->format, 1};
    *b = e;
    pthread_mutex_unlock(&lock);
    return r;
}

void rp_view_samples(VkImageView v, uint32_t samples) {
    pthread_mutex_lock(&lock);
    View *e = view_find(v);
    if (e) e->samples = samples;
    pthread_mutex_unlock(&lock);
}

void rp_destroy_view(VkDevice dev, VkImageView v, const VkAllocationCallbacks *a) {
    if (!v) return;
    pthread_mutex_lock(&lock);
    for (View **p = &views[view_bucket(v)]; *p; p = &(*p)->next)
        if ((*p)->v == v) {
            View *dead = *p;
            *p = dead->next;
            free(dead);
            break;
        }
    for (int i = 0; i < RP_TAB; i++)
        for (Fb **p = &passes[i].fbs; *p;) {
            Fb *f = *p;
            uint32_t k = 0;
            while (k < f->n && f->view[k] != v) k++;
            if (k == f->n) { p = &f->next; continue; }
            *p = f->next;
            vkDestroyFramebuffer(dev, f->fb, NULL);
            free(f);
        }
    pthread_mutex_unlock(&lock);
    vkDestroyImageView(dev, v, a);
}

static bool has_stencil(VkFormat f) {
    return f == VK_FORMAT_S8_UINT || (f >= VK_FORMAT_D16_UNORM_S8_UINT && f <= VK_FORMAT_D32_SFLOAT_S8_UINT);
}

static int pass_slot(const PassKey *k) {
    uint64_t h = 0xcbf29ce484222325ull;
    const uint32_t *w = (const uint32_t *)k;
    for (size_t i = 0; i < sizeof *k / 4; i++) h = (h ^ w[i]) * 0x100000001b3ull;
    uint32_t s = (uint32_t)(h ^ h >> 32) % RP_TAB;
    for (int probe = 0; passes[s].pass; s = (s + 1) % RP_TAB) {
        if (!memcmp(&passes[s].key, k, sizeof *k)) return (int)s;
        if (++probe == RP_TAB) FATAL("[vk] render passes: more than %d kinds\n", RP_TAB);
    }
    VkAttachmentDescription ad[RP_ATT];
    VkAttachmentReference ref[RP_ATT];
    uint32_t n = 0;
    for (uint32_t i = 0; i <= k->ncolor; i++) {
        ref[i] = (VkAttachmentReference){VK_ATTACHMENT_UNUSED, VK_IMAGE_LAYOUT_UNDEFINED};
        if (!k->at[i].fmt) continue;
        ref[i] = (VkAttachmentReference){n, k->at[i].layout};
        ad[n++] = (VkAttachmentDescription){.flags = VK_ATTACHMENT_DESCRIPTION_MAY_ALIAS_BIT, .format = k->at[i].fmt,
                                            .samples = (VkSampleCountFlagBits)k->samples, .loadOp = k->at[i].load,
                                            .storeOp = k->at[i].store, .stencilLoadOp = k->at[i].sload,
                                            .stencilStoreOp = k->at[i].sstore, .initialLayout = k->at[i].layout,
                                            .finalLayout = k->at[i].layout};
    }
    VkSubpassDescription sp = {.pipelineBindPoint = VK_PIPELINE_BIND_POINT_GRAPHICS, .colorAttachmentCount = k->ncolor,
                               .pColorAttachments = ref, .pDepthStencilAttachment = &ref[k->ncolor]};
    VkSubpassDependency self = {.srcStageMask = VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT,
                                .dstStageMask = VK_PIPELINE_STAGE_FRAGMENT_SHADER_BIT,
                                .srcAccessMask = VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT, .dstAccessMask = VK_ACCESS_SHADER_READ_BIT,
                                .dependencyFlags = VK_DEPENDENCY_BY_REGION_BIT};
    VkRenderPassCreateInfo ci = {.sType = VK_STRUCTURE_TYPE_RENDER_PASS_CREATE_INFO, .attachmentCount = n, .pAttachments = ad,
                                 .subpassCount = 1, .pSubpasses = &sp,
                                 .dependencyCount = k->ncolor ? 1 : 0, .pDependencies = &self};
    VK_CHECK(vkCreateRenderPass(g_vk.dev, &ci, NULL, &passes[s].pass));
    passes[s].key = *k;
    return (int)s;
}

VkRenderPass rp_for_pipeline(const VkPipelineRenderingCreateInfo *ri, uint32_t samples) {
    PassKey k;
    memset(&k, 0, sizeof k);
    k.ncolor = ri->colorAttachmentCount;
    k.samples = samples;
    if (k.ncolor >= RP_ATT) FATAL("[vk] render passes: %u colour attachments\n", k.ncolor);
    for (uint32_t i = 0; i <= k.ncolor; i++) {
        k.at[i].fmt = i < k.ncolor ? ri->pColorAttachmentFormats[i]
                                   : ri->depthAttachmentFormat ? ri->depthAttachmentFormat : ri->stencilAttachmentFormat;
        if (k.at[i].fmt) k.at[i].layout = VK_IMAGE_LAYOUT_GENERAL;
    }
    pthread_mutex_lock(&lock);
    VkRenderPass p = passes[pass_slot(&k)].pass;
    pthread_mutex_unlock(&lock);
    return p;
}

static VKAPI_ATTR void VKAPI_CALL begin(VkCommandBuffer cb, const VkRenderingInfo *ri) {
    PassKey k;
    VkImageView v[RP_ATT];
    VkClearValue clear[RP_ATT];
    uint32_t n = 0;
    memset(&k, 0, sizeof k);
    k.ncolor = ri->colorAttachmentCount;
    k.samples = 1;
    if (k.ncolor >= RP_ATT) FATAL("[vk] render passes: %u colour attachments\n", k.ncolor);
    const VkRenderingAttachmentInfo *d = ri->pDepthAttachment, *s = ri->pStencilAttachment;
    if (d && !d->imageView) d = NULL;
    if (s && !s->imageView) s = NULL;
    if (d && s && (d->imageView != s->imageView || d->imageLayout != s->imageLayout))
        FATAL("[vk] render passes: depth and stencil in two views\n");
    pthread_mutex_lock(&lock);
    for (uint32_t i = 0; i <= k.ncolor; i++) {
        const VkRenderingAttachmentInfo *a = i < k.ncolor ? &ri->pColorAttachments[i] : d ? d : s;
        if (!a || !a->imageView) continue;
        const View *e = view_find(a->imageView);
        if (!e) FATAL("[vk] render passes: a view made elsewhere\n");
        k.samples = e->samples;
        k.at[i].fmt = e->fmt;
        k.at[i].layout = a->imageLayout;
        k.at[i].load = a->loadOp;
        k.at[i].store = a->storeOp;
        clear[n] = a->clearValue;
        if (i == k.ncolor) {
            if (!d) k.at[i].load = VK_ATTACHMENT_LOAD_OP_LOAD, k.at[i].store = VK_ATTACHMENT_STORE_OP_STORE;
            if (has_stencil(e->fmt)) {
                k.at[i].sload = s ? s->loadOp : VK_ATTACHMENT_LOAD_OP_LOAD;
                k.at[i].sstore = s ? s->storeOp : VK_ATTACHMENT_STORE_OP_STORE;
                if (s) clear[n].depthStencil.stencil = s->clearValue.depthStencil.stencil;
            }
        }
        v[n++] = a->imageView;
    }
    uint32_t w = (uint32_t)ri->renderArea.offset.x + ri->renderArea.extent.width;
    uint32_t h = (uint32_t)ri->renderArea.offset.y + ri->renderArea.extent.height;
    int p = pass_slot(&k);
    Fb *f = passes[p].fbs;
    while (f && (f->w != w || f->h != h || f->layers != ri->layerCount || memcmp(f->view, v, n * sizeof *v))) f = f->next;
    if (!f) {
        f = calloc(1, sizeof *f);
        if (!f) FATAL("[vk] render passes: out of memory\n");
        *f = (Fb){.next = passes[p].fbs, .pass = passes[p].pass, .n = n, .w = w, .h = h, .layers = ri->layerCount};
        memcpy(f->view, v, n * sizeof *v);
        VkFramebufferCreateInfo ci = {.sType = VK_STRUCTURE_TYPE_FRAMEBUFFER_CREATE_INFO, .renderPass = f->pass,
                                      .attachmentCount = n, .pAttachments = v, .width = w, .height = h, .layers = f->layers};
        VK_CHECK(vkCreateFramebuffer(g_vk.dev, &ci, NULL, &f->fb));
        passes[p].fbs = f;
    }
    VkRenderPassBeginInfo bi = {.sType = VK_STRUCTURE_TYPE_RENDER_PASS_BEGIN_INFO, .renderPass = f->pass, .framebuffer = f->fb,
                                .renderArea = ri->renderArea, .clearValueCount = n, .pClearValues = clear};
    pthread_mutex_unlock(&lock);
    vkCmdBeginRenderPass(cb, &bi, VK_SUBPASS_CONTENTS_INLINE);
}

static VKAPI_ATTR void VKAPI_CALL end(VkCommandBuffer cb) { vkCmdEndRenderPass(cb); }

void rp_load(PFN_vkCmdBeginRendering *b, PFN_vkCmdEndRendering *e) {
    *b = begin;
    *e = end;
}
