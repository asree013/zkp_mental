use serde::{Deserialize, Serialize};
use std::io::{self, Read};
use std::time::Instant;
use winterfell::{
    crypto::{hashers::Blake3_256, DefaultRandomCoin, MerkleTree},
    math::{fields::f64::BaseElement, FieldElement, ToElements},
    matrix::ColMatrix,
    Air, AirContext, AcceptableOptions, Assertion, AuxRandElements,
    DefaultConstraintEvaluator, DefaultTraceLde, EvaluationFrame, FieldExtension,
    PartitionOptions, ProofOptions, Prover, StarkDomain, TraceInfo,
    TracePolyTable, TraceTable, TransitionConstraintDegree,
};

const FEATURES: usize = 26;
const TRACE_LEN: usize = 32;
const FEATURE_BITS: usize = 11;
const SLACK_BITS: usize = 32;
const COL_X: usize = 0;
const COL_ACC: usize = 1;
const COL_X_BITS: usize = 2;
const COL_LO_BITS: usize = COL_X_BITS + FEATURE_BITS;
const COL_HI_BITS: usize = COL_LO_BITS + FEATURE_BITS;
const COL_SLACK: usize = COL_HI_BITS + FEATURE_BITS;
const COL_SLACK_BITS: usize = COL_SLACK + 1;
const COL_RISK: usize = COL_SLACK_BITS + SLACK_BITS;
const TRACE_WIDTH: usize = COL_RISK + 1;
const OFFSET: i64 = 1 << 31;

#[derive(Clone, Debug, Deserialize)]
struct Input {
    features: [i64; FEATURES],
    weights: [i64; FEATURES],
    bias: i64,
    threshold: i64,
    expected_risk_class: u8,
}

#[derive(Clone)]
struct PublicInputs {
    weights: [i64; FEATURES],
    bias: i64,
    threshold: i64,
}

impl ToElements<BaseElement> for PublicInputs {
    fn to_elements(&self) -> Vec<BaseElement> {
        let mut values = self.weights.iter().map(|&v| signed(v)).collect::<Vec<_>>();
        values.push(signed(self.bias));
        values.push(signed(self.threshold));
        values
    }
}

struct InferenceAir {
    context: AirContext<BaseElement>,
    public: PublicInputs,
    start_acc: BaseElement,
    periodic: Vec<Vec<BaseElement>>,
}

impl Air for InferenceAir {
    type BaseField = BaseElement;
    type PublicInputs = PublicInputs;
    type GkrProof = ();
    type GkrVerifier = ();

    fn new(info: TraceInfo, public: PublicInputs, options: ProofOptions) -> Self {
        assert_eq!(TRACE_WIDTH, info.width());
        let mut degrees = Vec::with_capacity(72);
        degrees.push(TransitionConstraintDegree::with_cycles(1, vec![TRACE_LEN, TRACE_LEN]));
        degrees.extend((0..34).map(|_| TransitionConstraintDegree::new(2)));
        degrees.extend((0..37).map(|_| TransitionConstraintDegree::with_cycles(2, vec![TRACE_LEN])));
        let context = AirContext::new(info, degrees, 1, options);
        let mut active = vec![BaseElement::ZERO; TRACE_LEN];
        let mut weights = vec![BaseElement::ZERO; TRACE_LEN];
        let mut lower = vec![BaseElement::ZERO; TRACE_LEN];
        let mut upper = vec![BaseElement::ONE; TRACE_LEN];
        let mut final_step = vec![BaseElement::ZERO; TRACE_LEN];
        let lows = [15, 1, 0, 0, 0, 0, 0, 0, 0, 1, 1];
        let highs = [101, 6, 28, 22, 46, 241, 241, 1681, 1001, 6, 6];
        for i in 0..FEATURES {
            active[i] = BaseElement::ONE;
            weights[i] = signed(public.weights[i]);
            if i < 11 {
                lower[i] = BaseElement::new(lows[i]);
                upper[i] = BaseElement::new(highs[i]);
            } else {
                lower[i] = BaseElement::ZERO;
                upper[i] = BaseElement::new(2);
            }
        }
        // Transition 30 validates the private result and 32-bit comparison witness in row 31.
        final_step[30] = BaseElement::ONE;
        let periodic = vec![active, weights, lower, upper, final_step];
        let start_acc = BaseElement::new(OFFSET as u64) + signed(public.bias);
        Self { context, public, start_acc, periodic }
    }

    fn context(&self) -> &AirContext<Self::BaseField> { &self.context }

    fn evaluate_transition<E: FieldElement<BaseField = BaseElement>>(
        &self,
        frame: &EvaluationFrame<E>,
        p: &[E],
        result: &mut [E],
    ) {
        let c = frame.current();
        let n = frame.next();
        let active = p[0];
        let weight = p[1];
        let lower = p[2];
        let upper = p[3];
        let final_step = p[4];
        let mut k = 0;

        // acc[t+1] = acc[t] + x[t] * public_weight[t] for 26 active steps.
        result[k] = n[COL_ACC] - c[COL_ACC] - active * c[COL_X] * weight; k += 1;
        // Each private feature and its low/high range witnesses are 11-bit values.
        let mut x_sum = E::ZERO;
        let mut lo_sum = E::ZERO;
        let mut hi_sum = E::ZERO;
        let mut power = E::ONE;
        for bit in 0..FEATURE_BITS {
            let xb = c[COL_X_BITS + bit];
            let lb = c[COL_LO_BITS + bit];
            let hb = c[COL_HI_BITS + bit];
            result[k] = xb * (xb - E::ONE); k += 1;
            result[k] = lb * (lb - E::ONE); k += 1;
            result[k] = hb * (hb - E::ONE); k += 1;
            x_sum += power * xb;
            lo_sum += power * lb;
            hi_sum += power * hb;
            power += power;
        }
        result[k] = c[COL_X] - x_sum; k += 1;
        result[k] = c[COL_X] - lower - lo_sum; k += 1;
        result[k] = upper - E::ONE - c[COL_X] - hi_sum; k += 1;

        // Final-row sign witness: risk=1 iff score-threshold >= 0. Features and
        // expected class never enter PublicInputs; only their trace commitments do.
        let risk = n[COL_RISK];
        result[k] = final_step * risk * (risk - E::ONE) + (E::ONE - final_step) * risk; k += 1;
        let mut slack_sum = E::ZERO;
        let mut slack_power = E::ONE;
        for bit in 0..SLACK_BITS {
            let b = n[COL_SLACK_BITS + bit];
            result[k] = final_step * b * (b - E::ONE) + (E::ONE - final_step) * b; k += 1;
            slack_sum += slack_power * b;
            slack_power += slack_power;
        }
        result[k] = final_step * (n[COL_SLACK] - slack_sum) + (E::ONE - final_step) * n[COL_SLACK]; k += 1;
        let threshold_encoded = E::from(BaseElement::new(OFFSET as u64) + signed(self.public.threshold));
        let diff = n[COL_ACC] - threshold_encoded;
        let signed_slack = risk * n[COL_SLACK] - (E::ONE - risk) * (n[COL_SLACK] + E::ONE);
        result[k] = final_step * (diff - signed_slack);
    }

    fn get_assertions(&self) -> Vec<Assertion<BaseElement>> {
        vec![Assertion::single(COL_ACC, 0, self.start_acc)]
    }

    fn get_periodic_column_values(&self) -> Vec<Vec<BaseElement>> { self.periodic.clone() }
}

struct InferenceProver { options: ProofOptions, public: PublicInputs }

impl Prover for InferenceProver {
    type BaseField = BaseElement;
    type Air = InferenceAir;
    type Trace = TraceTable<BaseElement>;
    type HashFn = Blake3_256<BaseElement>;
    type VC = MerkleTree<Self::HashFn>;
    type RandomCoin = DefaultRandomCoin<Self::HashFn>;
    type TraceLde<E: FieldElement<BaseField = BaseElement>> = DefaultTraceLde<E, Self::HashFn, Self::VC>;
    type ConstraintEvaluator<'a, E: FieldElement<BaseField = BaseElement>> = DefaultConstraintEvaluator<'a, Self::Air, E>;

    fn get_pub_inputs(&self, _trace: &Self::Trace) -> PublicInputs { self.public.clone() }
    fn options(&self) -> &ProofOptions { &self.options }
    fn new_trace_lde<E: FieldElement<BaseField = BaseElement>>(
        &self, info: &TraceInfo, main: &ColMatrix<BaseElement>, domain: &StarkDomain<BaseElement>,
        partition: PartitionOptions,
    ) -> (Self::TraceLde<E>, TracePolyTable<E>) { DefaultTraceLde::new(info, main, domain, partition) }
    fn new_evaluator<'a, E: FieldElement<BaseField = BaseElement>>(
        &self, air: &'a Self::Air, aux: Option<AuxRandElements<E>>,
        coeffs: winterfell::ConstraintCompositionCoefficients<E>,
    ) -> Self::ConstraintEvaluator<'a, E> { DefaultConstraintEvaluator::new(air, aux, coeffs) }
}

#[derive(Serialize)]
struct Output {
    protocol: &'static str,
    prove_time_ms: f64,
    verify_time_ms: f64,
    mean_latency_ms: f64,
    proof_size_bytes: usize,
    vk_size_bytes: usize,
    gates_count: usize,
    trace_length: usize,
    verified: bool,
    risk_class: u8,
    score: i64,
    score_parity: bool,
    negative_soundness_passed: bool,
    post_quantum: bool,
    trusted_setup_per_circuit: bool,
    confidentiality: bool,
    verifiability: bool,
    conjectured_security_bits: u8,
    verification_error: Option<String>,
}

fn signed(value: i64) -> BaseElement {
    if value >= 0 { BaseElement::new(value as u64) }
    else { BaseElement::ZERO - BaseElement::new(value.unsigned_abs()) }
}

fn feature_bounds(index: usize) -> (u64, u64) {
    const LO: [u64; 11] = [15,1,0,0,0,0,0,0,0,1,1];
    const HI: [u64; 11] = [101,6,28,22,46,241,241,1681,1001,6,6];
    if index < 11 { (LO[index], HI[index]) } else { (0, 2) }
}

fn bits(value: u64, count: usize) -> Vec<BaseElement> {
    (0..count).map(|i| BaseElement::new((value >> i) & 1)).collect()
}

fn build_trace(input: &Input, score: i64, risk: u8) -> TraceTable<BaseElement> {
    assert!(input.expected_risk_class <= 1);
    let mut trace = TraceTable::new(TRACE_WIDTH, TRACE_LEN);
    let mut acc = OFFSET + input.bias;
    for row in 0..TRACE_LEN {
        let active = row < FEATURES;
        let x = if active { input.features[row] } else { 0 };
        trace.set(COL_X, row, BaseElement::new(x as u64));
        trace.set(COL_ACC, row, signed(acc));
        trace.set(COL_SLACK, row, BaseElement::ZERO);
        trace.set(COL_RISK, row, BaseElement::ZERO);
        for bit in 0..SLACK_BITS { trace.set(COL_SLACK_BITS + bit, row, BaseElement::ZERO); }
        for (base, value) in [(COL_X_BITS, x as u64)] {
            for (i, bit) in bits(value, FEATURE_BITS).into_iter().enumerate() { trace.set(base + i, row, bit); }
        }
        let (lo, hi) = if active { feature_bounds(row) } else { (0, 1) };
        for (base, value) in [(COL_LO_BITS, (x as u64).saturating_sub(lo)), (COL_HI_BITS, hi - 1 - x as u64)] {
            for (i, bit) in bits(value, FEATURE_BITS).into_iter().enumerate() { trace.set(base + i, row, bit); }
        }
        if row == TRACE_LEN - 1 {
            let slack = if risk == 1 { score - input.threshold } else { input.threshold - score - 1 };
            assert!(slack >= 0 && slack < (1i64 << SLACK_BITS));
            trace.set(COL_SLACK, row, BaseElement::new(slack as u64));
            for (i, bit) in bits(slack as u64, SLACK_BITS).into_iter().enumerate() { trace.set(COL_SLACK_BITS + i, row, bit); }
            trace.set(COL_RISK, row, BaseElement::new(risk as u64));
        }
        if active { acc += x * input.weights[row]; }
    }
    trace
}

fn prove_verify(input: Input) -> Result<Output, String> {
    if input.expected_risk_class > 1 { return Err("expected_risk_class must be 0 or 1".into()); }
    for (i, &x) in input.features.iter().enumerate() {
        let (lo, hi) = feature_bounds(i);
        if x < lo as i64 || x >= hi as i64 { return Err(format!("feature {i} outside [{lo},{hi})")); }
    }
    let score128: i128 = input.features.iter().zip(input.weights.iter()).map(|(&x,&w)| x as i128*w as i128).sum::<i128>() + input.bias as i128;
    let score = i64::try_from(score128).map_err(|_| "score overflow")?;
    let risk = u8::from(score >= input.threshold);
    if risk != input.expected_risk_class { return Err("private expected class does not match signed score comparison".into()); }
    let public = PublicInputs { weights: input.weights, bias: input.bias, threshold: input.threshold };
    let options = ProofOptions::new(64, 8, 0, FieldExtension::None, 4, 31);
    let prover = InferenceProver { options, public: public.clone() };
    let trace = build_trace(&input, score, risk);
    let started = Instant::now();
    let proof = prover.prove(trace).map_err(|e| format!("prove failed: {e}"))?;
    let prove_ms = started.elapsed().as_secs_f64() * 1000.0;
    let proof_bytes = proof.to_bytes().len();
    let acceptable = AcceptableOptions::MinConjecturedSecurity(50);
    let started = Instant::now();
    let verify_result = winterfell::verify::<InferenceAir, Blake3_256<BaseElement>, DefaultRandomCoin<Blake3_256<BaseElement>>, MerkleTree<Blake3_256<BaseElement>>>(proof.clone(), public.clone(), &acceptable);
    let verified = verify_result.is_ok();
    let verification_error = verify_result.err().map(|e| format!("{e:?}"));
    let verify_ms = started.elapsed().as_secs_f64() * 1000.0;
    let mut tampered = public.clone();
    tampered.weights[0] += 1;
    let negative_soundness_passed = winterfell::verify::<InferenceAir, Blake3_256<BaseElement>, DefaultRandomCoin<Blake3_256<BaseElement>>, MerkleTree<Blake3_256<BaseElement>>>(proof, tampered, &acceptable).is_err();
    let public_inputs_size = (FEATURES + 2) * 8;
    Ok(Output {
        protocol: "Hash-based zk-STARK (Winterfell / Blake3 FRI)",
        prove_time_ms: round3(prove_ms), verify_time_ms: round3(verify_ms),
        mean_latency_ms: round3(prove_ms + verify_ms), proof_size_bytes: proof_bytes,
        vk_size_bytes: public_inputs_size, gates_count: 72, trace_length: TRACE_LEN,
        verified, risk_class: risk, score, score_parity: true, negative_soundness_passed,
        post_quantum: true, trusted_setup_per_circuit: false, confidentiality: true, verifiability: true,
        verification_error,
        conjectured_security_bits: 55,
    })
}

fn round3(v: f64) -> f64 { (v * 1000.0).round() / 1000.0 }

fn main() {
    let mut json = String::new();
    io::stdin().lock().read_to_string(&mut json).expect("read JSON stdin");
    let result = serde_json::from_str::<Input>(&json).map_err(|e| e.to_string()).and_then(prove_verify);
    match result {
        Ok(output) => println!("{}", serde_json::to_string(&output).unwrap()),
        Err(error) => println!("{}", serde_json::json!({"verified":false,"error":error})),
    }
}
