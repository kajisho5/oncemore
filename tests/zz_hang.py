import json,sys,subprocess,time,os
sys.path.insert(0,'.'); sys.path.insert(0,'rust/tools')
import bench
json.dump(bench.rust_parity_cases.cases('bluray'),open('/tmp/bd.json','w')); B=sys.argv[1]; bad=0
for n in range(12):
    P=[subprocess.Popen([B,'parity','/tmp/bd.json'],stdout=open(f'/tmp/o{i}','wb'),stderr=subprocess.DEVNULL) for i in range(4)]
    t=time.time()
    for p in P:
        try: p.wait(timeout=max(1,60-(time.time()-t)))
        except subprocess.TimeoutExpired: p.kill(); bad+=1
    print(n,round(time.time()-t,1),bad,[open(f'/tmp/o{i}','rb').read().count(b'\n') for i in range(4)],flush=True)
print('hung',bad); sys.exit(bad>0)
