cd $S/ruby-wt; export KEEP=/dev/shm/shapes THREADS=1
r(){ n=$1; shift; nice $S/nn/bin/python -u $S/shapes/shapes.py $n 6 "$@" > $S/shapes/$n.log 2>&1 || echo "$n failed"; }
r attn KIND=attn WARM=0.02 & r attn-mid KIND=attn WARM=0.02 MID=1 & r grnn-mid MID=1 &
{ for k in 32 16 64 128; do r count$k KIND=count K=$k LR=0.01; done; echo counts done; } & wait; echo all done
