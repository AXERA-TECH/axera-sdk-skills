# Synthetic evaluation sample. Not captured from a board.
ifeq ($(strip $(SIGN_USE_RSA3072)),TRUE)
PUB_KEY         := $(TOOLS_PATH)/imgsign/key_3072/pubkey.pem
PRIV_KEY        := $(TOOLS_PATH)/imgsign/key_3072/private.pem
else
PUB_KEY         := $(TOOLS_PATH)/imgsign/public.pem
PRIV_KEY        := $(TOOLS_PATH)/imgsign/private.pem
endif
