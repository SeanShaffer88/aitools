[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [Parameter(Mandatory = $true)][string]$Name,
    [string]$Dir = '.'
)
$ErrorActionPreference = 'Stop'
$out = Join-Path $Dir 'CMakeLists.txt'
if ($PSCmdlet.ShouldProcess($out, "Generate C++20 CMakeLists.txt for $Name")) {
    New-Item -ItemType Directory -Path $Dir -Force | Out-Null
    @"
cmake_minimum_required(VERSION 3.22)
project($Name LANGUAGES CXX)
set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
if(MSVC)
  add_compile_options(/W4 /permissive- /utf-8)
endif()
add_executable($Name src/main.cpp)
"@ | Set-Content -Path $out -Encoding UTF8
    Write-Host "Wrote $out"
}
