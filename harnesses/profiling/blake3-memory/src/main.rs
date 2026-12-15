use std::{hint::black_box, time::Instant};

const MIB: usize = 1024 * 1024;
fn staged_hash(data: &[u8], step: usize, parallel: bool) -> blake3::Hash {
    let mut state = blake3::Hasher::new();
    for part in data.chunks(step) {
        if parallel {
            state.update_rayon(part);
        } else {
            state.update(part);
        }
    }
    state.finalize()
}
fn main() {
    let parity_only = match std::env::args().skip(1).collect::<Vec<_>>().as_slice() {
        [] => false,
        [flag] if flag == "--parity-only" => true,
        [flag] if flag == "--help" => {
            println!("aitools-blake3-memory [--parity-only]");
            return;
        }
        _ => {
            eprintln!("usage: aitools-blake3-memory [--parity-only]");
            std::process::exit(2);
        }
    };
    let pool = rayon::ThreadPoolBuilder::new()
        .num_threads(2)
        .build()
        .unwrap();
    let data: Vec<u8> = (0..64 * MIB)
        .map(|i| ((i.wrapping_mul(131) ^ (i >> 11) ^ (i >> 17)) & 255) as u8)
        .collect();
    let cases = [
        0,
        1,
        1023,
        1024,
        1025,
        MIB - 1,
        MIB,
        MIB + 1,
        4 * MIB - 1,
        4 * MIB,
        4 * MIB + 1,
        64 * MIB - 17,
        64 * MIB,
    ];
    for n in cases {
        let expected = blake3::hash(&data[..n]);
        assert_eq!(expected, staged_hash(&data[..n], MIB, false));
        for step in [MIB, 4 * MIB] {
            assert_eq!(
                expected,
                pool.install(|| staged_hash(&data[..n], step, true))
            );
        }
    }
    let expected = blake3::hash(&data);
    let mut mutated = data.clone();
    let i = MIB + 13;
    mutated[i] ^= 0x81;
    assert_ne!(expected, pool.install(|| staged_hash(&mutated, MIB, true)));
    drop(mutated);
    println!(
        "parity=13 inputs x 3 paths; mutation_detected=true; bytes={}; expected={}; threads={}",
        data.len(),
        expected,
        pool.current_num_threads()
    );
    if parity_only {
        return;
    }
    let time = |mode| {
        let start = Instant::now();
        let bytes = black_box(&data[..]);
        let actual = match mode {
            0 => staged_hash(bytes, MIB, false),
            1 => pool.install(|| staged_hash(bytes, MIB, true)),
            2 => pool.install(|| staged_hash(bytes, 4 * MIB, true)),
            _ => unreachable!(),
        };
        let elapsed = start.elapsed().as_secs_f64() * 1000.0;
        assert_eq!(expected, black_box(actual));
        elapsed
    };
    for mode in 0..3 {
        black_box(time(mode));
    }
    let mut values = [Vec::new(), Vec::new(), Vec::new()];
    for i in 0..9 {
        for j in 0..3 {
            let mode = (i + j) % 3;
            values[mode].push(time(mode));
        }
    }
    for (mode, raw) in values.iter_mut().enumerate() {
        raw.sort_unstable_by(f64::total_cmp);
        println!(
            "mode={} min_ms={:.3} median_ms={:.3} max_ms={:.3} samples={:?}",
            mode, raw[0], raw[4], raw[8], raw
        );
    }
}
