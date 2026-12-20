# Sourced by tools/ios.sh and tools/android.sh: fills in the signing variables
# they want from fastlane/.env (ignored by git, beside the store keys) when the
# environment has not set them. Plain KEY=value lines, read as text and never
# run; a value already in the environment wins.

LOCAL_ENV="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/fastlane/.env"
if [[ -f "$LOCAL_ENV" ]]; then
	while IFS='=' read -r key value || [[ -n "$key" ]]; do
		if [[ "$key" =~ ^[A-Z_][A-Z0-9_]*$ && -z "${!key:-}" ]]; then
			# As fastlane's dotenv reads the same line.
			value="${value%$'\r'}"
			if [[ "$value" =~ ^\"(.*)\"$ || "$value" =~ ^\'(.*)\'$ ]]; then
				value="${BASH_REMATCH[1]}"
			fi
			export "$key=$value"
		fi
	done <"$LOCAL_ENV"
fi
unset LOCAL_ENV key value
