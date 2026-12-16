pub struct Job {
    timeout_ms: u32,
}

pub fn run_job(job: Job) -> usize {
    job.timeout_ms
}
