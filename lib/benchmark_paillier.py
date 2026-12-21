"""Run 2048-bit Paillier HE benchmark on the held-out MindBridge test set."""
import json,sys
from pathlib import Path
import pandas as pd
ROOT=Path(__file__).resolve().parents[1]; sys.path.insert(0,str(ROOT))
from app.services.paillier_service import run_paillier_benchmark
if __name__=='__main__':
    result=run_paillier_benchmark(iterations=10,eval_full_testset=True)
    print(json.dumps(result,indent=2))
    pd.DataFrame([result]).to_csv(ROOT/'paillier_benchmark_results.csv',index=False)
    (ROOT/'paillier_benchmark_summary.json').write_text(json.dumps(result,indent=2))
