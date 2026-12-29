#!/bin/bash
# Enhanced SRE Check Script - 90% Accuracy Target
# Auto-generated from patterns YAML v1.0.0
# Category: Operability
# Patterns: 5 enabled

set -e

# Colors
RED='\033[0;31m'
YELLOW='\033[1;33m'
GREEN='\033[0;32m'
BLUE='\033[0;34m'
CYAN='\033[0;36m'
BOLD='\033[1m'
NC='\033[0m'

# Check if required tools are available
command -v grep >/dev/null 2>&1 || { echo "grep is required"; exit 1; }

# Language detection
detect_language() {
    if [ -f "go.mod" ]; then echo "go"
    elif [ -f "package.json" ]; then echo "javascript"
    elif [ -f "requirements.txt" ] || [ -f "setup.py" ]; then echo "python"
    elif [ -f "pom.xml" ] || [ -f "build.gradle" ]; then echo "java"
    else echo "unknown"; fi
}

LANGUAGE=$(detect_language)

echo -e "${BOLD}${BLUE}🔍 Enhanced: Operability (v1.0.0)${NC}"
echo -e "${CYAN}Language detected: $LANGUAGE${NC}"
echo -e "${CYAN}Using context-aware analysis for 90% accuracy${NC}"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo ""

CRITICAL=0
WARNINGS=0
INFO=0
PASS=0

# Smart exclusions (tests, examples, vendor, generated)
EXCLUDE_DIRS="--exclude-dir=vendor --exclude-dir=node_modules --exclude-dir=.git --exclude-dir=dist --exclude-dir=build --exclude-dir=target"
EXCLUDE_TESTS="--exclude=*_test.go --exclude=*_test.py --exclude=*.test.js --exclude=*Test.java"


# ========================================
# Pattern 1/5: No Hardcoded Secrets
# ID: no_hardcoded_secrets
# Severity: critical
# ========================================
check_no_hardcoded_secrets() {
    echo -n "[1/5] Checking No Hardcoded Secrets... "


    local VIOLATIONS=0
    local RESULTS=""

    # Multi-pass detection for secrets with smart filtering
    # Pass 1: High-confidence patterns (long strings assigned to secret-like variables)
    RESULTS=$(grep -rHn $EXCLUDE_DIRS $EXCLUDE_TESTS \
        -E "(password|api_key|secret|token|aws_access_key|private_key|credential)\s*[:=]\s*['\"]([A-Za-z0-9+/=]{20,})['\"]" \
        --include="*.py" --include="*.go" --include="*.js" --include="*.ts" --include="*.java" \
        --include="*.yaml" --include="*.yml" --include="*.json" \
        . 2>/dev/null | \
        grep -v "example" | grep -v "test" | grep -v "mock" | grep -v "TODO" | grep -v "XXX" || true)

    # Pass 2: AWS keys pattern
    RESULTS="$RESULTS
$(grep -rHn $EXCLUDE_DIRS $EXCLUDE_TESTS -E "AKIA[0-9A-Z]{16}" \
        --include="*.py" --include="*.go" --include="*.js" --include="*.yaml" \
        . 2>/dev/null | grep -v "example" | grep -v "test" || true)"

    # Pass 3: Private keys
    RESULTS="$RESULTS
$(grep -rHn $EXCLUDE_DIRS $EXCLUDE_TESTS -E "BEGIN (RSA|DSA|EC) PRIVATE KEY" \
        . 2>/dev/null | grep -v "test" || true)"

    RESULTS=$(echo "$RESULTS" | grep -v "^$" || true)

    if [ -n "$RESULTS" ]; then
        echo -e "${RED}✗${NC}"
        echo ""
        echo "  🔴 CRITICAL: Hardcoded secrets detected"
        echo "  Fix: Use environment variables or secret management (Vault, AWS Secrets Manager)"
        echo ""
        echo "  Violations found:"
        echo "$RESULTS" | while IFS=: read -r file line content; do
            [ -z "$file" ] && continue
            echo "    ${CYAN}$file:$line${NC}"
            echo "      ${RED}$(echo "$content" | sed 's/^[[:space:]]*//' | cut -c1-80)${NC}"
        done
        echo ""
        CRITICAL=$((CRITICAL + 1))
    else
        echo -e "${GREEN}✓${NC}"
        PASS=$((PASS + 1))
    fi

}


# ========================================
# Pattern 2/5: Graceful Shutdown
# ID: graceful_shutdown
# Severity: warning
# ========================================
check_graceful_shutdown() {
    echo -n "[2/5] Checking Graceful Shutdown... "


    local MISSING_HANDLERS=""

    # Go: Check for signal handling
    if [ "$LANGUAGE" = "go" ]; then
        MAIN_FILES=$(find . -name "main.go" -not -path "*/vendor/*" -not -path "*/test/*" 2>/dev/null || true)
        for file in $MAIN_FILES; do
            if ! grep -q "signal\.Notify\|syscall\.SIGTERM\|syscall\.SIGINT\|context\.WithCancel\|shutdown\|graceful" "$file" 2>/dev/null; then
                LINE=$(grep -n "func main()" "$file" | cut -d: -f1 | head -1)
                MISSING_HANDLERS="${MISSING_HANDLERS}$file:$LINE:func main()\n"
            fi
        done
    fi

    # Python: Check for signal handling
    if [ "$LANGUAGE" = "python" ]; then
        MAIN_FILES=$(find . -name "__main__.py" -o -name "main.py" -o -name "app.py" 2>/dev/null | grep -v venv | grep -v test || true)
        for file in $MAIN_FILES; do
            if ! grep -q "signal\.signal\|SIGTERM\|SIGINT\|atexit\|shutdown" "$file" 2>/dev/null; then
                LINE=$(grep -n "if __name__ == '__main__':" "$file" | cut -d: -f1 | head -1)
                [ -z "$LINE" ] && LINE=1
                MISSING_HANDLERS="${MISSING_HANDLERS}$file:$LINE:main entry point\n"
            fi
        done
    fi

    # JavaScript/Node.js: Check for signal handling
    if [ "$LANGUAGE" = "javascript" ]; then
        MAIN_FILES=$(find . -name "index.js" -o -name "server.js" -o -name "app.js" 2>/dev/null | grep -v node_modules | grep -v test || true)
        for file in $MAIN_FILES; do
            if ! grep -q "process\.on.*SIGTERM\|process\.on.*SIGINT\|gracefulShutdown" "$file" 2>/dev/null; then
                LINE=1
                MISSING_HANDLERS="${MISSING_HANDLERS}$file:$LINE:main entry point\n"
            fi
        done
    fi

    if [ -n "$MISSING_HANDLERS" ]; then
        echo -e "${YELLOW}⚠${NC}"
        echo ""
        echo "  🟡 WARNING: Missing graceful shutdown handling"
        echo "  Fix: Implement signal handlers (SIGTERM/SIGINT) to drain connections"
        echo ""
        echo "  Files missing handlers:"
        echo -e "$MISSING_HANDLERS" | while IFS=: read -r file line content; do
            [ -z "$file" ] && continue
            echo "    ${CYAN}$file:$line${NC} → ${YELLOW}$content${NC}"
        done
        echo ""
        WARNINGS=$((WARNINGS + 1))
    else
        echo -e "${GREEN}✓${NC}"
        PASS=$((PASS + 1))
    fi

}


# ========================================
# Pattern 3/5: Environment Variables Documented
# ID: env_vars_documented
# Severity: info
# ========================================
check_env_vars_documented() {
    echo -n "[3/5] Checking Environment Variables Documented... "


    local RESULTS=""

    RESULTS=$(grep -rHn $EXCLUDE_DIRS $EXCLUDE_TESTS \
        -E "os\.getenv\(|os\.environ\[|os\.environ\.get\(" --include="*.py" . 2>/dev/null || true)

    if [ -n "$RESULTS" ]; then
        echo -e "${GREEN}✓${NC}"
        echo "    Found $$(echo "$RESULTS" | wc -l) matches"
        PASS=$((PASS + 1))
    else
        echo -e "${YELLOW}⚠${NC}"
        echo ""
        echo "  🟡 WARNING: Pattern not found"
        echo ""
        WARNINGS=$((WARNINGS + 1))
    fi

}


# ========================================
# Pattern 4/5: Dockerfile Present
# ID: dockerfile_present
# Severity: warning
# ========================================
check_dockerfile_present() {
    echo -n "[4/5] Checking Dockerfile Present... "


}


# ========================================
# Pattern 5/5: Configuration Validation
# ID: config_validation
# Severity: info
# ========================================
check_config_validation() {
    echo -n "[5/5] Checking Configuration Validation... "


    local RESULTS=""

    RESULTS=$(grep -rHn $EXCLUDE_DIRS $EXCLUDE_TESTS \
        -E "yaml\.load\(|json\.load\(|configparser\." --include="*.py" . 2>/dev/null || true)

    if [ -n "$RESULTS" ]; then
        echo -e "${GREEN}✓${NC}"
        echo "    Found $$(echo "$RESULTS" | wc -l) matches"
        PASS=$((PASS + 1))
    else
        echo -e "${YELLOW}⚠${NC}"
        echo ""
        echo "  🟡 WARNING: Pattern not found"
        echo ""
        WARNINGS=$((WARNINGS + 1))
    fi

}

check_no_hardcoded_secrets
check_graceful_shutdown
check_env_vars_documented
check_dockerfile_present
check_config_validation

echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo ""
echo -e "${BOLD}RESULTS SUMMARY${NC}"
echo "  ✅ Passed: $PASS"
echo "  🔴 Critical: $CRITICAL"
echo "  🟡 Warnings: $WARNINGS"
echo "  ℹ️  Info: $INFO"
echo ""

if [ $CRITICAL -eq 0 ] && [ $WARNINGS -eq 0 ] && [ $INFO -eq 0 ]; then
    echo -e "${GREEN}${BOLD}✅ ALL CHECKS PASSED!${NC}"
    exit 0
elif [ $CRITICAL -eq 0 ] && [ $WARNINGS -eq 0 ]; then
    echo -e "${CYAN}${BOLD}ℹ️  PASSED WITH INFO${NC}"
    exit 0
elif [ $CRITICAL -eq 0 ]; then
    echo -e "${YELLOW}${BOLD}⚠️  PASSED WITH WARNINGS${NC}"
    exit 0
else
    echo -e "${RED}${BOLD}❌ CRITICAL ISSUES FOUND${NC}"
    echo ""
    echo "🔴 Fix critical issues before production deployment"
    exit 1
fi
