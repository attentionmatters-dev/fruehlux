# shellcheck shell=sh
# Sourced by fetch.sh and send.sh: describes the storage box and the encrypted
# folder on it to rclone, from the secrets mounted as files. rclone wants its passwords
# obscured; that is a format, not a protection.
export RCLONE_CONFIG=/tmp/rclone.conf
touch "$RCLONE_CONFIG"
export RCLONE_CONFIG_BOX_TYPE=sftp
RCLONE_CONFIG_BOX_HOST="$(cat /box/BOX_HOST)"
export RCLONE_CONFIG_BOX_HOST
RCLONE_CONFIG_BOX_USER="$(cat /box/BOX_USER)"
export RCLONE_CONFIG_BOX_USER
export RCLONE_CONFIG_BOX_PORT=23
export RCLONE_CONFIG_BOX_KNOWN_HOSTS_FILE=/box/KNOWN_HOSTS
# The box offers several kinds of host key and only the Ed25519 one is recorded: without
# this line rclone asks for another kind and the comparison fails.
export RCLONE_CONFIG_BOX_HOST_KEY_ALGORITHMS=ssh-ed25519
RCLONE_CONFIG_BOX_PASS="$(rclone obscure - < /box/BOX_PASSWORD)"
export RCLONE_CONFIG_BOX_PASS
export RCLONE_CONFIG_COPY_TYPE=crypt
export RCLONE_CONFIG_COPY_REMOTE=box:copies
export RCLONE_CONFIG_COPY_FILENAME_ENCRYPTION=off
export RCLONE_CONFIG_COPY_DIRECTORY_NAME_ENCRYPTION=false
RCLONE_CONFIG_COPY_PASSWORD="$(rclone obscure - < /keys/COPY_PASSWORD)"
export RCLONE_CONFIG_COPY_PASSWORD
