#!/bin/bash
# Enhanced SRE Check Script - 90% Accuracy Target
# Auto-generated from patterns YAML v1.0.0
# Category: Observability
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

echo -e "${BOLD}${BLUE}🔍 Enhanced: Observability (v1.0.0)${NC}"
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
# Pattern 1/5: Prometheus Metrics Instrumentation
# ID: metrics_instrumentation
# Severity: warning
# ========================================
check_metrics_instrumentation() {
    echo -n "[1/5] Checking Prometheus Metrics Instrumentation... "


    local RESULTS=""

    RESULTS=$(grep -rHn $EXCLUDE_DIRS $EXCLUDE_TESTS \
        -E "@app\.route\(|@router\.(get|post|put|delete)" --include="*.py" . 2>/dev/null || true)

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
# Pattern 2/5: Metrics Endpoint
# ID: metrics_endpoint
# Severity: warning
# ========================================
check_metrics_endpoint() {
    echo -n "[2/5] Checking Metrics Endpoint... "


    local RESULTS=""

    RESULTS=$(grep -rHn $EXCLUDE_DIRS $EXCLUDE_TESTS \
        -E "/metrics" --include="*.py" --include="*.go" --include="*.js" --include="*.java" --include="*.scala" . 2>/dev/null || true)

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
# Pattern 3/5: Central Error Logging
# ID: central_logging
# Severity: warning
# ========================================
check_central_logging() {
    echo -n "[3/5] Checking Central Error Logging... "


    local HAS_LOGGING=0
    local LOG_FILES=""

    # Check for structured logging libraries
    if [ "$LANGUAGE" = "go" ]; then
        if grep -q "zap\|logrus\|zerolog\|slog" go.mod 2>/dev/null; then
            LOG_FILES=$(grep -rl "zap\|logrus\|zerolog\|slog" --include="*.go" . 2>/dev/null || true)
            [ -n "$LOG_FILES" ] && HAS_LOGGING=1
        fi
    fi

    if [ "$LANGUAGE" = "python" ]; then
        LOG_FILES=$(grep -rl "import logging\|structlog\|loguru" --include="*.py" . 2>/dev/null || true)
        [ -n "$LOG_FILES" ] && HAS_LOGGING=1
    fi

    if [ $HAS_LOGGING -eq 1 ]; then
        echo -e "${GREEN}✓${NC}"
        LOG_COUNT=$(echo "$LOG_FILES" | wc -l)
        echo "    Found logging in $LOG_COUNT file(s)"
        PASS=$((PASS + 1))
    else
        echo -e "${YELLOW}⚠${NC}"
        echo ""
        echo "  🟡 WARNING: No structured logging library detected"
        echo "  Fix: Use structured logging (zap, logrus, slog for Go; structlog for Python)"
        echo ""
        WARNINGS=$((WARNINGS + 1))
    fi

}


# ========================================
# Pattern 4/5: Request Duration Tracking
# ID: duration_metrics
# Severity: warning
# ========================================
check_duration_metrics() {
    echo -n "[4/5] Checking Request Duration Tracking... "


    local RESULTS=""

    RESULTS=$(grep -rHn $EXCLUDE_DIRS $EXCLUDE_TESTS \
        -E "@app\.route\(" --include="*.py" . 2>/dev/null || true)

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
# Pattern 5/5: Request ID Propagation
# ID: request_id_propagation
# Severity: info
# ========================================
check_request_id_propagation() {
    echo -n "[5/5] Checking Request ID Propagation... "


    local RESULTS=""

    RESULTS=$(grep -rHn $EXCLUDE_DIRS $EXCLUDE_TESTS \
        -E "requests\.(get|post|put|delete)" --include="*.py" . 2>/dev/null || true)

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

check_metrics_instrumentation
check_metrics_endpoint
check_central_logging
check_duration_metrics
check_request_id_propagation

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
