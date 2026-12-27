{ ... }:

{
  # Leave /etc/localtime writable by timedated. Seed the original Blix zone
  # on first boot without replacing a user's selection on subsequent boots.
  time.timeZone = null;
  systemd.tmpfiles.rules = [ "L /etc/localtime - - - - /etc/zoneinfo/America/New_York" ];
}
