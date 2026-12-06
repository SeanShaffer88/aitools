#!/usr/bin/env bash
set -euo pipefail

NAME="" DIR="" DRY_RUN=0

usage() {
  cat <<'EOF'
Usage: new-kotlin-project.sh --name myapp [--dir DIR] [--dry-run]

Scaffolds a Gradle Kotlin JVM project from templates/kotlin/.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --name) NAME="${2:?--name needs a value}"; shift 2 ;;
    --dir) DIR="${2:?--dir needs a value}"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

if [[ -z "$NAME" ]]; then echo "--name is required" >&2; usage; exit 2; fi
DIR="${DIR:-$NAME}"
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PKG="com.example.$NAME"

if [[ $DRY_RUN -eq 1 ]]; then
  echo "[dry-run] would scaffold $DIR (build.gradle.kts, settings.gradle.kts, src/main/kotlin/$PKG/Main.kt)"
  exit 0
fi

mkdir -p "$DIR/src/main/kotlin/$(echo "$PKG" | tr . /)" "$DIR/src/test/kotlin/$(echo "$PKG" | tr . /)"
sed "s/myapp/$NAME/g; s/com.example.myapp/$PKG/g" "$REPO_ROOT/templates/kotlin/build.gradle.kts" > "$DIR/build.gradle.kts"
sed "s/myapp/$NAME/g" "$REPO_ROOT/templates/kotlin/settings.gradle.kts" > "$DIR/settings.gradle.kts"
cat > "$DIR/src/main/kotlin/$(echo "$PKG" | tr . /)/Main.kt" <<KT
package $(echo "$PKG")

fun main() {
    println("Hello from $NAME")
}
KT
cat > "$DIR/src/test/kotlin/$(echo "$PKG" | tr . /)/MainTest.kt" <<KT
package $(echo "$PKG")

import kotlin.test.Test
import kotlin.test.assertEquals

class MainTest {
    @Test
    fun smoke() {
        assertEquals(4, 2 + 2)
    }
}
KT
echo "Scaffolded Kotlin project at $DIR"
echo "Build with: bash tools/kotlin/gradle-build.sh --project $DIR --task test"
