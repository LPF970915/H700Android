# Apply after the Source64 product, in a separate user candidate only.
# This property overlay does not certify SELinux, signatures or boot security.
roc_release_keys := ro.secure ro.adb.secure ro.debuggable persist.sys.usb.config service.adb.tcp.port persist.adb.tcp.port
roc_release_patterns := $(foreach p,$(roc_release_keys),$(p)=%)
PRODUCT_PROPERTY_OVERRIDES := $(filter-out $(roc_release_patterns),$(PRODUCT_PROPERTY_OVERRIDES))
PRODUCT_DEFAULT_PROPERTY_OVERRIDES := $(filter-out $(roc_release_patterns),$(PRODUCT_DEFAULT_PROPERTY_OVERRIDES))
# First boot keeps the authenticated 0.0.4 USB default. Stored choices override
# it when the data partition is mounted. Never force it back in an init trigger.
# Inherited property lists expand late; uniq-pairs keeps the FIRST value.
PRODUCT_SYSTEM_DEFAULT_PROPERTIES := ro.secure=1 ro.adb.secure=1 ro.debuggable=0 persist.sys.usb.config=mtp,adb service.adb.tcp.port=-1 persist.adb.tcp.port=-1 $(filter-out $(roc_release_patterns),$(PRODUCT_SYSTEM_DEFAULT_PROPERTIES))
PRODUCT_PACKAGES := $(filter-out su Superuser,$(PRODUCT_PACKAGES))
GLOBAL_REMOVED_PACKAGES += su Superuser

# Private RC. The public community overlay has a separate identity.
ROC_OS_VERSION := 0.0.5-rc1
PRODUCT_SYSTEM_DEFAULT_PROPERTIES := ro.roc.os.version=$(ROC_OS_VERSION) $(filter-out ro.roc.os.version=%,$(PRODUCT_SYSTEM_DEFAULT_PROPERTIES))
override BUILD_DISPLAY_ID := ROC_OS_ARM64_ver$(ROC_OS_VERSION)
