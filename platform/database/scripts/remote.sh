# Sourced by fetch.sh and send.sh: describes the storage box and the encrypted
# folder on it to rclone, from the environment. rclone wants its passwords
# obscured; that is a format, not a protection.
export RCLONE_CONFIG=/tmp/rclone.conf
touch "$RCLONE_CONFIG"
export RCLONE_CONFIG_BOX_TYPE=sftp
export RCLONE_CONFIG_BOX_HOST="$BOX_HOST"
export RCLONE_CONFIG_BOX_USER="$BOX_USER"
export RCLONE_CONFIG_BOX_PORT=23
export RCLONE_CONFIG_BOX_KNOWN_HOSTS_FILE=/box/KNOWN_HOSTS
RCLONE_CONFIG_BOX_PASS="$(rclone obscure "$BOX_PASSWORD")"
export RCLONE_CONFIG_BOX_PASS
export RCLONE_CONFIG_COPY_TYPE=crypt
export RCLONE_CONFIG_COPY_REMOTE=box:copies
export RCLONE_CONFIG_COPY_FILENAME_ENCRYPTION=off
export RCLONE_CONFIG_COPY_DIRECTORY_NAME_ENCRYPTION=false
RCLONE_CONFIG_COPY_PASSWORD="$(rclone obscure "$COPY_PASSWORD")"
export RCLONE_CONFIG_COPY_PASSWORD
