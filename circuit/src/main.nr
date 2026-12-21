fn main(
    features: [i32; 26],
    weights: pub [i32; 26],
    bias: pub i32,
    threshold: pub i32,
    expected_risk_class: u8
) {
    assert(features[0] >= 15 & features[0] <= 100);
    assert(features[1] >= 1 & features[1] <= 5);
    assert(features[2] >= 0 & features[2] <= 27);
    assert(features[3] >= 0 & features[3] <= 21);
    assert(features[4] >= 0 & features[4] <= 45);
    assert(features[5] >= 0 & features[5] <= 240);
    assert(features[6] >= 0 & features[6] <= 240);
    assert(features[7] >= 0 & features[7] <= 1680);
    assert(features[8] >= 0 & features[8] <= 1000);
    assert(features[9] >= 1 & features[9] <= 5);
    assert(features[10] >= 1 & features[10] <= 5);
    for i in 11..26 { assert(features[i] >= 0 & features[i] <= 1); }
    let mut score: i64 = bias as i64;
    for i in 0..26 { score = score + (features[i] as i64) * (weights[i] as i64); }
    let result: u8 = if score >= threshold as i64 { 1 } else { 0 };
    assert(result == expected_risk_class);
}
