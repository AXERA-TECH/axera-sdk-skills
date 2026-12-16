---
name: sdk-bsp-axhelix-build
description: 面向客户的 AX8860/X6 SDK 环境准备、安装展开、容器编译与 BSP 构建。覆盖编译工具链与依赖检查、SDK 解压与 sdk_unpack.sh 展开、podman 容器编译、make plist 工程发现、CORE_MODULES/BIN_MODULES 模块发现、全量/单模块编译、rootfs 与 ROOTFS_FLAVOR 打包、axp/pac/swu 生成，以及本次新产物的验证。Use whenever a user asks to prepare the AX8860 build environment, install/unpack an AXHELIX SDK package, build in a podman container, run make plist, build an AX8860 or X6 project or module (bl1/atf/uboot/optee/linux/rootfs), run clean/all/install/axp/pac/swu, choose ROOTFS_FLAVOR, or locate the newest AX8860 .axp output.
---

# AX8860 / X6 BSP Build

面向客户的 AX8860/X6 SDK 构建技能，覆盖「环境准备 → 安装展开 → 编译 → 打包 → 产物验证」全流程。

- 支持目标 SDK 的 `plist` 中实际列出的 `AX8860_*` 和 `X6_emmc` 工程。
- 环境准备默认**只检查并报告缺失项**，不擅自执行 `apt/pip/sudo`；经用户确认后才执行。
- 范围止于 `axp`/`pac`/`swu` 产物；**AXDL 烧写不属于本技能**。
- 遵循用户选择的 SDK 根目录，把它记为 `AX8860_ROOT`，不硬编码开发者路径。

## 1. Establish context

1. 从用户显式路径或当前工作目录解析 `AX8860_ROOT`；若路径位于 `build/out` 深层，向上回溯到同时包含 `build/Makefile` 与 `build/projects/` 的 SDK 根目录。
2. 校验布局：

   ```bash
   test -f "$AX8860_ROOT/build/Makefile"
   test -d "$AX8860_ROOT/build/projects"
   ```

   任一检查失败就停止并报告缺失路径，不得替换成别的 SDK 树。
3. 记录 `AX8860_ROOT`；后续所有命令都相对于它书写。

## 2. Environment preparation（检查 + 报告，人审）

默认**只探测、只报告**，不要直接执行安装。先逐项检查，汇总缺失项及对应命令，等用户确认后再执行。

### 2.1 依赖包检查

检查以下命令/包是否可用（`command -v` 或 `dpkg -s`），缺失时给出 `sudo apt-get install ...` 建议：

```text
make  gcc  g++  gdb  build-essential
libc6:i386  lib32stdc++6  lib32z1  zlib1g-dev
libncurses5-dev  ncurses-term  libncursesw5-dev
u-boot-tools  texinfo  texlive  gawk
libssl-dev  openssl  bc  bison  flex
device-tree-compiler(dtc)  ninja-build  podman  kmod
python3-pip
```

pip 包（`python3 -m pip show` 或 `pip3 list` 检查）：

```text
lxml  cmake  pyelftools  rsa  pycryptodome
```

> 低版本 Ubuntu 需要 `lib32z1`，否则编译时报 `libz.so.1` 缺失。

### 2.2 工具链检查

1. 检查交叉工具链是否已安装：

   ```bash
   aarch64-none-linux-gnu-gcc -v
   ```

   预期输出版本号。工具链版本为 `arm-gnu-toolchain-13.3.rel1-x86_64-aarch64-none-linux-gnu`。
2. 检查 SDK 里的编译器配置：`build/cross_arm64_glibc.mak` 的 `CROSS` 变量必须指向实际工具链路径（发布包默认写死为 `/usr/local/arm-gnu-toolchain-13.3.rel1-x86_64-aarch64-none-linux-gnu/bin/aarch64-none-linux-gnu-`）。若工具链装在别处，提示用户改该文件。
3. 未安装时，报告安装步骤（解压到 `/usr/local/`、追加 `PATH`、修改 `cross_arm64_glibc.mak`），等用户确认后再执行。

### 2.3 /bin/sh 检查

检查 `/bin/sh` 是否指向 `dash`（Ubuntu 默认）：

```bash
readlink -f /bin/sh
```

若为 `dash`，提示执行 `sudo dpkg-reconfigure dash` 并选择「No」。

> 本节始终以「缺失清单 + 待执行命令」形式输出，不自动执行任何安装动作。

## 3. Install & unpack SDK

1. 解压 SDK 包：

   ```bash
   tar -xvf AXHELIX_SDK_Vx.x.x.tgz
   ```

   得到 `AXHELIX_SDK_Vx.x.x` 目录（记为 `AX8860_ROOT`）。
2. 展开 SDK 内容（内核/u-boot/atf/optee 源码默认联网下载，或用本地包路径替代）：

   ```bash
   cd "$AX8860_ROOT"
   ./sdk_unpack.sh
   ```

   四个源码可分别用本地包指定，避免联网：

   ```bash
   ./sdk_unpack.sh -k ~/kernel/linux/linux-6.18.33.tar.gz \
                   -u ~/boot/uboot/u-boot-2026.01.tar.bz2 \
                   -a ~/boot/atf/lts-v2.8.36.zip \
                   -o ~/boot/optee/4.6.0.zip
   ```

3. 校验展开结果（缺失则报告，不要继续编译）：

   ```bash
   test -d "$AX8860_ROOT/boot/atf/arm-trusted-firmware-lts-v2.8.36"
   test -d "$AX8860_ROOT/boot/uboot/u-boot-2026.01"
   test -d "$AX8860_ROOT/boot/optee/optee_os-4.6.0"
   test -d "$AX8860_ROOT/kernel/linux/linux-6.18.33"
   ```

4. 清理（逆向操作）：`./sdk_clean.sh` 会删除 `build/app/axcl/rootfs/boot/kernel/msp/third-party/tools` 等展开产物。
   **强警示：该脚本不保留用户修改/新增文件，执行前必须提示用户备份私有数据。**

> **编译前置**：SDK 包只带 AX patch，不含 `linux-6.18.33`、`u-boot-2026.01`、`lts-v2.8.36`、`4.6.0` 四个第三方源码。重新编译内核、私有驱动或 BL1/ATF/U-Boot/OP-TEE 前，必须先通过 `sdk_unpack.sh` 联网下载，或用 `-k/-u/-a/-o` 提供本地源码包并打好 patch，否则这些模块无法编译。仅重打 AXP 且不重编上述模块时可跳过。

## 4. Container build（可选，免装工具链）

若宿主机不装交叉工具链，可用 podman 容器编译：

```bash
# 1. 确认 podman
podman --version
# 2. 拉取编译镜像（约 2.3 GB）
podman pull registry.cn-hangzhou.aliyuncs.com/axera/helix:v1.0
# 3. 启动容器（源码目录挂载到 /workspace）
podman run -it --rm --name helix-compiler --pids-limit 0 \
    -v "$AX8860_ROOT":/workspace -w /workspace \
    registry.cn-hangzhou.aliyuncs.com/axera/helix:v1.0 /bin/bash
# 4. 容器内编译
cd /workspace/build
make p=AX8860_emmc clean all install axp -j64
# 5. 退出
exit
# 6. 确认容器已自动删除
podman ps -a
```

- `--rm` 使容器退出后自动删除；`--pids-limit 0` 解除进程数限制（高核并发编译需加）。
- 产物经 `-v` 挂载直接写回宿主机 `$AX8860_ROOT`，容器删除后仍保留。

## 5. Discover projects & modules

### 5.1 工程列表

```bash
make -C "$AX8860_ROOT/build" plist
```

以 `plist` 实时输出为准。客户 SDK 的 `AX8860_*` 工程通常为：

```text
AX8860_nor
AX8860_nand
AX8860_emmc
AX8860_card
AX8860_ssd
```

X6 使用 `X6_emmc`；选择前必须确认目标 SDK 的 `plist` 实际列出该工程。工程名不明确时先跑 `plist`，不要猜。

### 5.2 模块列表

客户 SDK 的 `build/Makefile` 用 `CORE_MODULES` 与 `BIN_MODULES` 定义模块。查看实时列表（**必须带 `p=$PROJECT`**，否则 `project.mak` 会报未指定工程）：

```bash
make -C "$AX8860_ROOT/build" p="$PROJECT" list
```

或检索 Makefile：

```bash
rg -n -C 2 '^(CORE_MODULES|BIN_MODULES)[[:space:]]*' "$AX8860_ROOT/build/Makefile"
```

客户 SDK 典型模块：

```text
CORE_MODULES:
  kernel/linux
  boot/bl1            # fdl + spl
  boot/atf
  boot/uboot
  kernel/osdrv/private_drv
  kernel/osdrv/ext_drv/pcie
  third-party
  boot/optee          # 仅 SUPPORT_OPTEE=TRUE
BIN_MODULES:
  msp/sample
  app
  build/axcl          # 仅 AXCL_HOST_ROOTFS=yes
  rootfs
```

## 6. Choose a workflow

执行前先说明 `AX8860_ROOT`、`PROJECT`、范围、准确命令和预期产物。选择最小有效工作流：

- **full** — 完整固件构建，或依赖不确定时；
- **module** — 隔离的单模块改动，依赖已知；
- **fast AXP** — 组件与镜像已构建安装，仅重打包。

记录构建开始时间（与后续产物 mtime 比较）：

```bash
AX8860_BUILD_START_EPOCH=$(date +%s)
```

## 7. Full build

```bash
make -C "$AX8860_ROOT/build" p="$PROJECT" clean all install axp -j8
```

- 并行度 `-j` 由 `build/config.mak` 的 `DEFAULT_BUILD_JOBS`（上限 8）与 `MAKE_BUILD_FLAGS`/`NINJA_BUILD_FLAGS` 统一透传，无需按模块手写固定并行度。
- `axp` 仅在命令行同时含 `all`/`install` 时才依赖 `install`；上面的 `clean all install axp` 是完整流程。

### 7.1 ROOTFS_FLAVOR

`AX8860_emmc` 与 `AX8860_ssd` 的典型根文件系统选择如下（以目标 SDK 的工程配置为准）：

| 值 | 含义 |
| --- | --- |
| 不指定或 `ROOTFS_FLAVOR=buildroot` | 默认 Buildroot 根文件系统 |
| `ROOTFS_FLAVOR=debian` | Debian 根文件系统 |
| `ROOTFS_FLAVOR=buildroot,debian` | 同时生成两种及各自 AXP |

```bash
make -C "$AX8860_ROOT/build" p="$PROJECT" ROOTFS_FLAVOR=debian clean all install axp
```

`X6_emmc` 在已检查的 V0.9 SDK 中默认 `ROOTFS_FLAVOR=debian`，不是 Buildroot；支持的选项及打包行为以目标 SDK 的 `build/projects/X6_emmc/` 为准。Debian 构建前确认 `rootfs/arm64/glibc/debian_rootfs/debian_rootfs_base.tar.gz` 存在。分步编译时各命令必须使用相同的 `ROOTFS_FLAVOR`。

X6 打包可能检查 kernel `Image` 中的 rescue initramfs，以保证 rootfs 分区自动扩容。若检查失败，核对目标 SDK 的 kernel 配置和工程 Makefile，重新编译并安装内核；不要绕过检查。

## 8. Module builds

### 8.1 BL1（含 fdl + spl）

```bash
make -C "$AX8860_ROOT/boot/bl1" p="$PROJECT" clean all install
```

### 8.2 ATF

产出 `atf_bl31_signed.bin`：

```bash
make -C "$AX8860_ROOT/boot/atf" p="$PROJECT" clean all install
```

### 8.3 U-Boot

产出 `u-boot_signed.bin`：

```bash
make -C "$AX8860_ROOT/boot/uboot" p="$PROJECT" clean all install
```

### 8.4 OP-TEE

仅当所选工程的 `SUPPORT_OPTEE=TRUE` 时编译；否则跳过，不要假设所有工程都包含：

```bash
make -C "$AX8860_ROOT/boot/optee" p="$PROJECT" clean all install
```

### 8.5 Linux

产出 `boot_signed.bin`：

```bash
make -C "$AX8860_ROOT/kernel/linux" p="$PROJECT" clean all install
```

### 8.6 rootfs 重打包

`image` 只收集已有产物，不编译缺失依赖；首次使用或切换工程后，先完成第 7 节全量编译：

```bash
# 工程默认 rootfs（X6_emmc 默认 Debian）
make -C "$AX8860_ROOT/rootfs" p="$PROJECT" image
# Debian
make -C "$AX8860_ROOT/rootfs" p="$PROJECT" ROOTFS_FLAVOR=debian clean all install image
```

Debian 需先确认 `rootfs/arm64/glibc/debian_rootfs/debian_rootfs_base.tar.gz` 存在。

## 9. Package & verify artifact

### 9.1 AXP

```bash
make -C "$AX8860_ROOT/build" p="$PROJECT" axp
```

命名规则：

- 默认：`build/out/<PROJECT>_<VERSION>_<时间戳>_glibc.axp`
- Debian：`build/out/<PROJECT>_debian_rootfs_<VERSION>_<时间戳>_glibc.axp`

产物镜像位于 `build/out/<PROJECT>_glibc/images/`（如 `spl_*_signed.bin`、`fdl2_signed.bin`、`atf_bl31_signed.bin`、`u-boot_signed.bin`、`boot_signed.bin`、`rootfs_sparse.ext4`、`soc_sparse.ext4`、`opt_sparse.ext4`、`param_sparse.ext4`）。

**fast AXP 前置**：同一 SDK、同一 `PROJECT` 已完成第 7 节全量构建；否则先完成 full。

### 9.2 PAC（AX8860_card）

```bash
make -C "$AX8860_ROOT/build" p="$PROJECT" pac
```

`AX8860_card` 的 `pac`/`axp` 会额外编两种 SPL（`type=pcie` 与 `type=pcie_nor`），产物含 `.pac` 与 `.axp`。

### 9.3 SWU（OTA A/B）

仅 `SUPPORT_OTA_AB=TRUE` 时可用：

```bash
make -C "$AX8860_ROOT/build" p="$PROJECT" swu
```

### 9.4 验证本次 AXP

`build/out` 可能有多份历史包，禁止用任意 `*.axp` 通配。优先用助手：

```bash
"<skill-dir>/scripts/find-latest-axp.sh" "$AX8860_ROOT/build/out"
```

回退：

```bash
find "$AX8860_ROOT/build/out" -type f -name '*.axp' -printf '%T@\t%TY-%Tm-%Td %TH:%TM:%TS\t%s\t%p\n' | sort -nr
```

比较最新候选的 mtime 与 `AX8860_BUILD_START_EPOCH`，确认是本轮创建/更新，而非旧包。硬门禁：命令退出码 `0`、无终止错误、打包脚本 `make_axp.py` 输出 `----- SUCCESS -----`（日志标记辅助判断，工具版本可能省略，最终以退出码 + 新产物为准）。报告绝对路径、mtime、字节数，需要时附 `sha256sum`。

## 10. Failure handling & report

失败时保留首个失败目标与错误块，不要倾倒整个日志。区分编译/安装失败与打包/产物校验失败。

返回摘要包含：

1. `AX8860_ROOT` 与 `PROJECT`（及 `ROOTFS_FLAVOR`）；
2. 所选工作流（`full`/`module`/`fast AXP`）与范围；
3. 准确命令与退出码；
4. 成功依据或首个失败目标/错误块；
5. 最新 AXP 绝对路径、时间戳、大小、SHA256（可选），及 `created/updated during this run: yes|no`；
6. 未验证假设与下一步。

## 11. Rule priority

1. 处理目标 SDK 实际列出的 `AX8860_*` 和 `X6_emmc` 工程；
2. 环境准备只检查+报告，人审后才执行；
3. 工程与模块以 `plist`/`list` 实时输出为准，不写死；
4. 并行度遵循 `config.mak` 的 `DEFAULT_BUILD_JOBS`/`MAKE_BUILD_FLAGS`/`NINJA_BUILD_FLAGS` 与 `order.mk`，不按模块手写固定并行度；
5. `axp` 仅在命令行含 `all`/`install` 时才依赖 `install`；单独 `make axp` 只打包不触发全量安装；
6. 执行任何 `clean` 或 `sdk_clean.sh` 前，确认清理范围并提示私有数据备份。
