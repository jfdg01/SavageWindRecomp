#pragma once
#include "vk.h"

void rp_load(PFN_vkCmdBeginRendering *begin, PFN_vkCmdEndRendering *end);
void rp_view_samples(VkImageView view, uint32_t samples);
VkRenderPass rp_for_pipeline(const VkPipelineRenderingCreateInfo *ri, uint32_t samples);
VkResult rp_create_view(VkDevice dev, const VkImageViewCreateInfo *ci, const VkAllocationCallbacks *a, VkImageView *out);
void rp_destroy_view(VkDevice dev, VkImageView view, const VkAllocationCallbacks *a);
