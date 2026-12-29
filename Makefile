.PHONY: all generate enhanced test clean validate

all: generate

# Generate standard scripts and skills from pattern YAML files
generate:
	@echo "🔄 Generating standard from pattern YAML files..."
	@python3 generators/generate-all-patterns.py
	@echo ""
	@echo "🔄 Generating critical patterns..."
	@python3 generators/generate-patterns.py

# Generate ENHANCED scripts with 90% accuracy
enhanced:
	@echo "🚀 Generating ENHANCED scripts (90% accuracy target)..."
	@python3 generators/generate-enhanced-scripts.py

# Validate YAML syntax
validate:
	@echo "✓ Validating sre-patterns.yaml..."
	@python3 -c "import yaml; yaml.safe_load(open('mappings/sre-patterns.yaml'))"
	@echo "✅ YAML is valid"

# Test generated scripts
test:
	@echo "🧪 Testing generated scripts..."
	@if [ -d "../sre-checks-demo" ]; then \
		cd ../sre-checks-demo && ../sre-standards/generated/check-operability.sh; \
	else \
		echo "⚠️  No test service found. Create a sample service to test."; \
	fi

# Test enhanced scripts
test-enhanced:
	@echo "🧪 Testing ENHANCED scripts..."
	@if [ -d "../spm-events" ]; then \
		cd ../spm-events && ../sre-standards/generated/check-sre-enhanced.sh; \
	else \
		echo "⚠️  spm-events not found"; \
	fi

# Clean generated files
clean:
	@echo "🧹 Cleaning generated files..."
	@rm -f generated/*.sh
	@echo "✅ Cleaned"

# Show current version
version:
	@echo "SRE Standards Version: $$(cat VERSION)"

# Bump version
bump-minor:
	@echo "📌 Bumping minor version..."
	@CURRENT=$$(cat VERSION); \
	MAJOR=$$(echo $$CURRENT | cut -d. -f1); \
	MINOR=$$(echo $$CURRENT | cut -d. -f2); \
	PATCH=$$(echo $$CURRENT | cut -d. -f3); \
	NEW_MINOR=$$((MINOR + 1)); \
	echo "$$MAJOR.$$NEW_MINOR.0" > VERSION; \
	echo "Version bumped: $$CURRENT → $$(cat VERSION)"

bump-patch:
	@echo "📌 Bumping patch version..."
	@CURRENT=$$(cat VERSION); \
	MAJOR=$$(echo $$CURRENT | cut -d. -f1); \
	MINOR=$$(echo $$CURRENT | cut -d. -f2); \
	PATCH=$$(echo $$CURRENT | cut -d. -f3); \
	NEW_PATCH=$$((PATCH + 1)); \
	echo "$$MAJOR.$$MINOR.$$NEW_PATCH" > VERSION; \
	echo "Version bumped: $$CURRENT → $$(cat VERSION)"

# Help
help:
	@echo "SRE Standards - Central Control Repo"
	@echo ""
	@echo "Usage:"
	@echo "  make generate           Generate standard scripts and skills from YAML"
	@echo "  make enhanced           Generate ENHANCED scripts (90% accuracy)"
	@echo "  make validate           Validate YAML syntax"
	@echo "  make test               Test standard scripts"
	@echo "  make test-enhanced      Test enhanced scripts"
	@echo "  make clean              Remove generated files"
	@echo "  make version            Show current version"
	@echo "  make bump-minor         Bump minor version (x.Y.z)"
	@echo "  make bump-patch         Bump patch version (x.y.Z)"
