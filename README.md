# k50-kernel-build

Redmi K50（`rubens` / MT6895）的 **5.10.66 内核重编**，用于给 Droidspaces 补齐 namespace 支持。

目标：在**不破坏原厂 vendor 模块加载**的前提下，把内核换成开启了
`SYSVIPC` / `POSIX_MQUEUE` / `IPC_NS` / `PID_NS` / `DEVTMPFS` 的版本。

## 为什么能保住原厂模块

GKI 内核开了 `SYSVIPC` / `POSIX_MQUEUE` 会给 `task_struct` 和 `user_struct` 加字段、移动
ABI，原厂模块（WiFi / 触摸 / 相机 / 充电）随即因为符号 CRC 不匹配而拒载，开机无限重启。

`patches/` 里两个补丁把这两个字段**挪进 ABI 已经预留的 padding 槽位**，结构体大小和偏移
不变，所以导出符号的 CRC 跟着不变。

```
001.GKI-below-6.12-fix_sysvipc_kabi_*.patch                 -> task_struct 的 sysv_sem / sysv_shm
002.5.10_or_lower_use_android_abi_padding_for_posix_mqueue.patch -> user_struct 的 mq_bytes
```

来源：Droidspaces 官方 `Documentation/resources/kernel-patches/GKI/below-kernel-6.12/`。

三个 `001` 变体用不同的 padding 槽位，默认试 `6_7_8`；若刷完开机循环重启，换 `3_4_5` 或
`1_2_3` 重新编。

## 为什么以设备自己的 config 为基线

`config/stock_defconfig` 是从设备 `/proc/config.gz` dump 出来的（6701 行，对应
`V13.0.13.0.SLNCNXM` 原厂内核），**不是**源码树里那份 `rubens_defconfig`（那只是 566 行的
增量 fragment，直接用会缺一大堆选项，编出来的内核与原厂差异巨大）。

## vermagic 为什么要硬写

原厂 `uname -r`：

```
5.10.66-android12-9-00001-gd262b276948e-ab8291727
```

拆解 = `5.10.66` + `-android12-9`（KMI_GENERATION=9）+ `-00001`（SCMVERSION）+
`-gd262b276948e`（git describe）+ `-ab8291727`（BUILD_NUMBER）。

源码树 HEAD 是 `270b8491`，与原厂的 `d262b276948e` 不同，靠自动推导永远对不上。
所以 workflow 里关掉 `LOCALVERSION_AUTO` 和 `MODULE_SCMVERSION`，把整串塞进
`CONFIG_LOCALVERSION`，让 vermagic 逐字节等于原厂。**这一步不做，模块全部拒载。**

## 输出

`boot-k50-droidspaces.img`（header v4，只换 kernel，ramdisk / cmdline / signature 原样）。

## 刷入

```bash
fastboot flash boot_a boot-k50-droidspaces.img
fastboot reboot
```

## 回退

原厂 boot 就在 `boot/stock-boot.img`（SHA256 `d8a67b45…7245b9`）：

```bash
fastboot flash boot_a stock-boot.img
```

## 已确认的前置条件

| 项 | 状态 |
|---|---|
| `task_struct` 的 `ANDROID_KABI_RESERVE(6)(7)(8)` | 空闲，未被 MTK 占用 ✅ |
| `user_struct` 的 `ANDROID_KABI_RESERVE(1)(2)` + `OEM_DATA_ARRAY(1,2)` | 空闲 ✅ |
| 原厂 `CFI_CLANG` / `LTO_CLANG` / `MODVERSIONS` | 全部 `=y`，故必须用 AOSP 原配 clang |
| 工具链 | `clang-r416183b`（`build.config.common` 指定） |
| runner | `ubuntu-22.04`（`clang-r416183b` 需要 `libtinfo5`，24.04 已移除） |

## 不能开的选项

`CONFIG_CFS_BANDWIDTH`、`CONFIG_CGROUP_PIDS` 会 resize 调度器与 cgroup 结构，没有 padding
补丁能覆盖，开了就是全体 vendor 模块拒载。`scripts/apply_config.py` 会强制把它们保持关闭。

代价：Droidspaces 的 `--cpus` 和 `--pids-limit` 不可用（应用里对应开关会变灰），其余功能正常。
