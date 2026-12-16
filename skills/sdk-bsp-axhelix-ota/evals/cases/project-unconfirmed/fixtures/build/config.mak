# Synthetic evaluation sample. Not captured from a board.
ROOTFS_DMVERITY ?= FALSE
include projects/$(PROJECT)/project.mak
ROOTFS_FLAVOR ?= buildroot
