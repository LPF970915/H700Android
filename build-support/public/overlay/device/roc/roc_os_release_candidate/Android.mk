LOCAL_PATH := $(call my-dir)
ifeq ($(TARGET_PRODUCT),roc_os_release_candidate)
# ProvisionReceiver checks the actual signed APK. Independent builds use their
# own keys, so a fixed production digest would prevent keyboard setup.
include $(CLEAR_VARS)
LOCAL_MODULE := ROCLeanbackChecksum
LOCAL_MODULE_CLASS := ETC
LOCAL_MODULE_TAGS := optional
LOCAL_MODULE_STEM := leanback.sha256
LOCAL_MODULE_PATH := $(TARGET_OUT_ETC)/rgsp
include $(BUILD_SYSTEM)/base_rules.mk
$(LOCAL_BUILT_MODULE): $(TARGET_OUT_APPS)/LeanbackIME/LeanbackIME.apk
	@mkdir -p $(dir $@)
	@digest="$$(sha256sum < "$<")" && printf '%s\n' "$${digest%% *}" > "$@"

# This parent Makefile owns discovery of the existing launcher child too.
roc_candidate_modules_path := $(LOCAL_PATH)
include $(roc_candidate_modules_path)/Launcher/Android.mk
include $(roc_candidate_modules_path)/Lid/Android.mk
include $(roc_candidate_modules_path)/TimeDefaults/Android.mk
# The retained Source64 parent gates these Make modules on its own product name.
# Import the guarded Gralloc and the user-only Wi-Fi writer variant.
roc_candidate_source64_path := device/roc/roc_os_source64
GRALLOC_API_VERSION := 1.x
include $(roc_candidate_source64_path)/gralloc-variant/Android.mk
include $(roc_candidate_modules_path)/Wifi/Android.mk
endif
