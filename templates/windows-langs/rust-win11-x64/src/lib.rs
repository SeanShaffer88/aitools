pub fn greeting(name: &str) -> String {
    format!("Hello {name} on Windows 11 x64")
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn formats_greeting() {
        assert_eq!(greeting("dev"), "Hello dev on Windows 11 x64");
    }
}
