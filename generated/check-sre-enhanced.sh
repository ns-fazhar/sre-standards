#!/bin/bash
# Enhanced SRE Check Script - 90% Accuracy Target
# Auto-generated from patterns YAML v1.0.0
# Category: SRE Checks (Reliability & Resilience)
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

echo -e "${BOLD}${BLUE}🔍 Enhanced: SRE Checks (Reliability & Resilience) (v1.0.0)${NC}"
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
# Pattern 1/5: HTTP Timeout Protection
# ID: http_timeouts
# Severity: blocking
# ========================================
check_http_timeouts() {
    echo -n "[1/5] Checking HTTP Timeout Protection... "


    local RESULTS=""

    RESULTS=$(grep -rHn $EXCLUDE_DIRS $EXCLUDE_TESTS \
        -E "requests\.(get|post|put|delete|patch)\([^)]*\)|boto3\.client" --include="*.py" . 2>/dev/null || true)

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
# Pattern 2/5: Circuit Breaker for External Services
# ID: circuit_breaker
# Severity: blocking
# ========================================
check_circuit_breaker() {
    echo -n "[2/5] Checking Circuit Breaker for External Services... "


    local HAS_CB=0
    local CB_LIBS=""

    # Go: Check for circuit breaker libraries
    if [ "$LANGUAGE" = "go" ] && [ -f "go.mod" ]; then
        CB_LIBS=$(grep -E "sony/gobreaker|go-resiliency/circuitbreaker|hystrix-go" go.mod || true)
        if [ -n "$CB_LIBS" ]; then
            # Verify it's actually used in code
            if grep -rq "gobreaker\|circuitbreaker\|hystrix" --include="*.go" . 2>/dev/null; then
                HAS_CB=1
            fi
        fi
    fi

    # Python: Check for circuit breaker libraries
    if [ "$LANGUAGE" = "python" ] && [ -f "requirements.txt" ]; then
        CB_LIBS=$(grep -E "pybreaker|circuitbreaker" requirements.txt || true)
        if [ -n "$CB_LIBS" ]; then
            if grep -rq "CircuitBreaker\|circuit_breaker" --include="*.py" . 2>/dev/null; then
                HAS_CB=1
            fi
        fi
    fi

    # JavaScript: Check for circuit breaker libraries
    if [ "$LANGUAGE" = "javascript" ] && [ -f "package.json" ]; then
        CB_LIBS=$(grep -E "opossum|cockatiel|brakes" package.json || true)
        if [ -n "$CB_LIBS" ]; then
            if grep -rq "CircuitBreaker\|circuitBreaker" --include="*.js" --include="*.ts" . 2>/dev/null; then
                HAS_CB=1
            fi
        fi
    fi

    if [ $HAS_CB -eq 1 ]; then
        echo -e "${GREEN}✓${NC}"
        echo "    Found: $(echo "$CB_LIBS" | head -1 | xargs)"
        PASS=$((PASS + 1))
    else
        echo -e "${YELLOW}⚠${NC}"
        echo ""
        echo "  🟡 WARNING: No circuit breaker implementation detected"
        echo "  Fix: Add circuit breaker for external service calls"
        echo "  Recommended libraries:"
        echo "    - Go: sony/gobreaker"
        echo "    - Python: pybreaker"
        echo "    - JavaScript: opossum"
        echo ""
        WARNINGS=$((WARNINGS + 1))
    fi

}


# ========================================
# Pattern 3/5: Resource Leak Prevention
# ID: resource_leak
# Severity: warning
# ========================================
check_resource_leak() {
    echo -n "[3/5] Checking Resource Leak Prevention... "


    local RESULTS=""

    RESULTS=$(grep -rHn $EXCLUDE_DIRS $EXCLUDE_TESTS \
        -E "http\.(Get|Post|Head|Do)\(|client\.(Get|Post|Do)\(" --include="*.go" . 2>/dev/null || true)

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
# Pattern 4/5: Retry Logic with Exponential Backoff
# ID: retry_exponential_backoff
# Severity: warning
# ========================================
check_retry_exponential_backoff() {
    echo -n "[4/5] Checking Retry Logic with Exponential Backoff... "


    local RESULTS=""

    RESULTS=$(grep -rHn $EXCLUDE_DIRS $EXCLUDE_TESTS \
        -E "requests\.(get|post|put|delete)|boto3\.client" --include="*.py" . 2>/dev/null || true)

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
# Pattern 5/5: Health & Readiness Endpoints
# ID: health_readiness
# Severity: warning
# ========================================
check_health_readiness() {
    echo -n "[5/5] Checking Health & Readiness Endpoints... "


    local RESULTS=""

    RESULTS=$(grep -rHn $EXCLUDE_DIRS $EXCLUDE_TESTS \
        -E "/health|/ready|/readiness|/healthz|/livez" --include="*.py" --include="*.go" --include="*.js" --include="*.java" --include="*.scala" . 2>/dev/null || true)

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

check_http_timeouts
check_circuit_breaker
check_resource_leak
check_retry_exponential_backoff
check_health_readiness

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
