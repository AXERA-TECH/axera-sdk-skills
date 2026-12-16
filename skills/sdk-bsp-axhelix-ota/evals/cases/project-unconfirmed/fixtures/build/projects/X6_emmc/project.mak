# Synthetic evaluation sample. Not captured from a board.
ROOTFS_FLAVOR ?= debian

AX_BOOT_OPTIMIZATION_SUPPORT   := FALSE
ifeq ($(strip $(ROOTFS_FLAVOR)),debian)
ROOTFS_DMVERITY                := FALSE
else
ROOTFS_DMVERITY                := TRUE
endif
ifeq ($(strip $(AX_BOOT_OPTIMIZATION_SUPPORT)),TRUE)
AX_SPL_UBOOT_KERNEL_SUPPORT    := FALSE
else
AX_SPL_UBOOT_KERNEL_SUPPORT    := TRUE
endif
ifeq ($(strip $(ROOTFS_FLAVOR)),debian)
SUPPORT_OTA_AB                 := FALSE
else
SUPPORT_OTA_AB                 := TRUE
endif
AXERA_EMMC_ALTBOOT             := TRUE
AXERA_EMMC_GPT                 := TRUE
