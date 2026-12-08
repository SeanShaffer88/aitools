fn main() {
    let args: Vec<String> = std::env::args().collect();
    if args.iter().any(|a| a == "--version") {
        println!("win11_x64_app 0.1.0 (x86_64-pc-windows-msvc)");
        return;
    }
    println!("{}", win11_x64_app::greeting("world"));
}
