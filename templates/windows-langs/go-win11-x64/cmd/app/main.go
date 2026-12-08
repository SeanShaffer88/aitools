package main

import (
	"flag"
	"fmt"
	"runtime"
)

func main() {
	ver := flag.Bool("version", false, "print version")
	flag.Parse()
	if *ver {
		fmt.Println("win11x64app 0.1.0 (windows/amd64)")
		return
	}
	fmt.Printf("Hello Windows 11 x64 (%s/%s)\n", runtime.GOOS, runtime.GOARCH)
}
