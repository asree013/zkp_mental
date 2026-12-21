pragma circom 2.1.9;
include "circomlib/circuits/comparators.circom";
include "circomlib/circuits/bitify.circom";
include "circomlib/circuits/mux1.circom";

template Groth16StudentInference() {
    signal input features[26];
    signal input expected_risk_class;
    signal input expected_score; // private: OFFSET + exact signed fixed-point score
    signal input weights[26]; // 2^31 + signed fixed-point weight
    signal input bias;        // 2^31 + signed fixed-point bias
    signal input threshold;
    signal computed_risk;

    // Input ranges match circuit/src/main.nr; all are bounded integers.
    var lo[11] = [15,1,0,0,0,0,0,0,0,1,1];
    var hi[11] = [101,6,28,22,46,241,241,1681,1001,6,6];
    component bits[11]; component ge[11]; component lt[11];
    for (var i=0; i<11; i++) {
        bits[i] = Num2Bits(32); bits[i].in <== features[i];
        ge[i] = GreaterEqThan(32); ge[i].in[0] <== features[i]; ge[i].in[1] <== lo[i]; ge[i].out === 1;
        lt[i] = LessThan(32); lt[i].in[0] <== features[i]; lt[i].in[1] <== hi[i]; lt[i].out === 1;
    }
    for (var j=11; j<26; j++) features[j] * (features[j]-1) === 0;
    expected_risk_class * (expected_risk_class-1) === 0;

    // Split signed dot-product into nonnegative accumulators to avoid field-wrap
    // ambiguity when comparing a negative score. Encoded signed values use 2^31 + v.
    var OFFSET = 2147483648;
    signal pos[27]; signal neg[27];
    signal weighted[26]; signal posTerm[26]; signal negTerm[26];
    component positive[26]; component mag[26];
    pos[0] <== 0; neg[0] <== 0;
    for (var k=0; k<26; k++) {
        positive[k] = GreaterEqThan(32); positive[k].in[0] <== weights[k]; positive[k].in[1] <== OFFSET;
        mag[k] = Mux1(); mag[k].c[0] <== OFFSET-weights[k]; mag[k].c[1] <== weights[k]-OFFSET; mag[k].s <== positive[k].out;
        weighted[k] <== features[k] * mag[k].out;
        posTerm[k] <== weighted[k] * positive[k].out;
        negTerm[k] <== weighted[k] * (1-positive[k].out);
        pos[k+1] <== pos[k] + posTerm[k];
        neg[k+1] <== neg[k] + negTerm[k];
    }
    component biasPositive = GreaterEqThan(32); biasPositive.in[0] <== bias; biasPositive.in[1] <== OFFSET;
    component biasMag = Mux1(); biasMag.c[0] <== OFFSET-bias; biasMag.c[1] <== bias-OFFSET; biasMag.s <== biasPositive.out;
    signal posFinal; signal negFinal;
    posFinal <== pos[26] + biasMag.out*biasPositive.out;
    negFinal <== neg[26] + biasMag.out*(1-biasPositive.out);
    posFinal + OFFSET === negFinal + expected_score;
    // Compare pos+bias against neg+threshold (threshold is nonnegative).
    component result = GreaterEqThan(64);
    result.in[0] <== posFinal;
    result.in[1] <== negFinal + threshold;
    computed_risk <== result.out;
    computed_risk === expected_risk_class;
}
component main {public [weights, bias, threshold]} = Groth16StudentInference();
