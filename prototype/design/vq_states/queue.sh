cd /dev/shm/vq; until [ -s s80.out ] && grep -q "^s80" tries.log && grep -q "^p85" lone.log; do sleep 3; done
export PROCS=2; bash mtry.sh f-f NET=0.3 START=more SMOOTH=300
export MCTX=mctx2; ROW=2 bash mbase.sh > mbase2.log 2>&1; tail -2 mbase2.log; bash mtry.sh g-a NET=0.3 START=more SMOOTH=80; bash mtry.sh g-b NET=0.3 START=more SMOOTH=300; grep "\.out" mtries.log | cut -c1-230
