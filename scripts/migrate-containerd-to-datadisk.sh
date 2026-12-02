#!/usr/bin/env bash
# 将 containerd 数据目录从根分区(/var/lib/containerd) 迁移到大盘(/mnt/data)
# 原因: Docker 29 使用 containerd 镜像存储, 镜像层写在 /var/lib/containerd,
#        它位于根分区(空间紧张), 大镜像(paddle/torch 等) 会撑爆根分区。
# 用法: sudo bash scripts/migrate-containerd-to-datadisk.sh
set -euo pipefail

SRC=/var/lib/containerd
DST=/mnt/data/containerd

if [[ $EUID -ne 0 ]]; then
  echo "请用 root 运行:  sudo bash $0" >&2
  exit 1
fi

echo "==> 停止 docker 与 containerd (会停掉所有容器)"
systemctl stop docker docker.socket 2>/dev/null || true
systemctl stop containerd

echo "==> 迁移数据 $SRC -> $DST"
mkdir -p "$DST"
# 用 rsync 保留权限/硬链接; 若无 rsync 改用 cp -a
if command -v rsync >/dev/null; then
  rsync -aHAX --numeric-ids "$SRC"/ "$DST"/
else
  cp -a "$SRC"/. "$DST"/
fi

echo "==> 备份旧目录并用软链接指向新目录"
mv "$SRC" "${SRC}.bak-$(date +%Y%m%d)"
ln -s "$DST" "$SRC"

echo "==> 重启服务"
systemctl start containerd
systemctl start docker

echo "==> 验证"
sleep 2
docker info 2>/dev/null | grep -iE "Docker Root Dir|Storage Driver" || true
df -h / /mnt/data
echo
echo "确认容器正常后, 可删除备份:  sudo rm -rf ${SRC}.bak-*"
