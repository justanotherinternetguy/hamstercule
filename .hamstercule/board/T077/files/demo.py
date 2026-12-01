import sys, json; sys.path.insert(0,"tests"); sys.path.insert(0,".")
import test_metrics as T, unittest
class D(T.Arms):
    def runTest(self):
        ev=[]; n=0
        for i in range(5):
            for seed in (True, False):
                n+=1; ev+=self.run_(n,f"T{n:03d}",arms={"seed":seed,"map":i%2==0},fe=(30000 if seed else 60000)+1000*i)
        ev+=self.run_(99,"T099",v=1)
        print("\n".join(T.metrics.agent_lines(T.metrics.agents(self.ws, ev))))
r=unittest.TextTestRunner().run(D()); sys.exit(not r.wasSuccessful())
