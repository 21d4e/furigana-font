cd /dev/shm/vq; until grep -q "^n30" net.log && grep -q "^n10" net.log; do sleep 2; done
export MCTX=mctx2 PROCS=3; bash mtry.sh g-c NET=3 START=more SMOOTH=150; bash mtry.sh g-d NET=3 START=more SMOOTH=80; grep "^g-.*out" mtries.log | cut -c1-240
