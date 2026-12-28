cd /dev/shm/vq; bash net.sh n10 NET=10 START=more SMOOTH=20 LONE=0.85 & sleep 20; bash net.sh n30 NET=30 START=more SMOOTH=20 LONE=0.85; wait; tail -2 net.log
