export function greet(name: string): string {
  return `Hello ${name} on Windows 11 x64`;
}
if (process.argv.includes("--version")) {
  console.log("win11-ts-app 0.1.0 (win32-x64)");
} else {
  console.log(greet("world"));
}
