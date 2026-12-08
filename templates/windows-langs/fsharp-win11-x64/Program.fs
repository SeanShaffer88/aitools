[<EntryPoint>]
let main argv =
    if Array.contains "--version" argv then
        printfn "win11-fsharp-app 0.1.0 (win-x64)"
    else
        printfn "Hello Windows 11 x64 F#"
    0
