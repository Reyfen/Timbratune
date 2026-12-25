#!/usr/bin/env bash
# Builds the signed App Store .ipa on a Mac (Xcode, .NET 10 SDK and `dotnet workload install ios`),
# and with --upload sends it to TestFlight. .github/workflows/ios.yml runs this; it works on any
# Mac whose keychain holds the distribution certificate and that has the profile installed.
#
#   scripts/build-ios.sh [--build-number N] [--upload] [--release]
#
# Environment:
#   IOS_CODESIGN_KEY      signing identity (default: the first "Apple Distribution" one found)
#   IOS_PROVISION         provisioning profile name (default: "Timbratune AppStore")
#   ASC_KEY_ID, ASC_ISSUER_ID   App Store Connect API key, for --upload; the .p8 file must be at
#                         ~/.appstoreconnect/private_keys/AuthKey_<ASC_KEY_ID>.p8
# Output: publish/Timbratune-ios/Timbratune-v<Version>-ios.ipa
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
build_number=1
upload=false
release=false
if [ "${GITHUB_REF_TYPE:-}" = tag ]; then release=true; fi
while [ $# -gt 0 ]; do
  case "$1" in
    --build-number) build_number="$2"; shift 2 ;;
    --upload) upload=true; shift ;;
    --release) release=true; shift ;;
    *) echo "Unknown argument: $1" >&2; exit 2 ;;
  esac
done

version="$(sed -n 's:.*<Version>\(.*\)</Version>.*:\1:p' "$root/Directory.Build.props" | head -1)"
version="$(echo "$version" | cut -d. -f1-3)"
provision="${IOS_PROVISION:-Timbratune AppStore}"
key="${IOS_CODESIGN_KEY:-}"
if [ -z "$key" ]; then
  key="$(security find-identity -v -p codesigning | sed -n 's/.*"\(Apple Distribution[^"]*\)".*/\1/p' | head -1)"
fi
if [ -z "$key" ]; then
  echo "No \"Apple Distribution\" signing identity in the keychain (security find-identity -v -p codesigning)." >&2
  exit 1
fi
echo "Signing Timbratune $version ($build_number)"

engine_stage="$(mktemp -d)"
trap 'rm -rf -- "$engine_stage"' EXIT
: "${TT_ENGINE_ARCHIVE:?Set the path to the device framework archive}"
: "${TT_ENGINE_SHA256:?Set the expected SHA-256 digest from the private build}"
engine_version="$(python3 "$root/scripts/inject_ios.py" "$TT_ENGINE_ARCHIVE" "$TT_ENGINE_SHA256" "$engine_stage/apple" "$version")"
# The footer uses the verified file revision. The .tmbr exporter uses the product
# version and the signed app always has a three-part marketing version.
product_version="$engine_version"
if [ "$release" = true ]; then product_version="$version"; fi
echo "In-app version $engine_version, export version $product_version"
out="$root/publish/Timbratune-ios"
rm -rf "$out"
dotnet publish "$root/src/Reyfen.Timbratune.iOS/Reyfen.Timbratune.iOS.csproj" -c Release \
  -p:PrivateEngineDir="$engine_stage/apple" \
  -p:Version="$product_version" -p:FileVersion="$engine_version" \
  -p:BuildIpa=true \
  -p:ApplicationVersion="$build_number" \
  -p:CodesignKey="$key" \
  -p:CodesignProvision="$provision" \
  -o "$out"

ipa="$(find "$out" -maxdepth 1 -name '*.ipa' | head -1)"
if [ -z "$ipa" ]; then echo "No .ipa in $out" >&2; exit 1; fi
final="$out/Timbratune-v$version-ios.ipa"
mv "$ipa" "$final"
find "$out" -mindepth 1 -not -name "$(basename "$final")" -exec rm -rf {} + 2>/dev/null || true
echo "Built $final"
# Require the signed framework, exclude all loose neural resources and symbols.
python3 - "$final" "$version" "$build_number" "$engine_version" <<'PY'
import sys, zipfile, plistlib
with zipfile.ZipFile(sys.argv[1]) as ipa:
    names=ipa.namelist()
    assert not any(n.lower().endswith(('.onnx','/common.bin','/decoder.bin','.pk8','.p8','.p12','.pdb','.cs')) for n in names)
    roots=[n[:-len('Info.plist')] for n in names if n.startswith('Payload/') and n.count('/')==2 and n.endswith('.app/Info.plist')]
    assert len(roots)==1
    root=roots[0]
    meta=plistlib.loads(ipa.read(root+'Info.plist'))
    assert meta['CFBundleIdentifier']=='pl.eleanorakagner.timbratune' and set(meta['UIDeviceFamily'])=={1,2}
    assert meta['CFBundleShortVersionString']==sys.argv[2] and str(meta['CFBundleVersion'])==sys.argv[3]
    assert len(sys.argv[2].split('.'))==3
    for name in ('TimbratuneEngine','libSkiaSharp','libHarfBuzzSharp','miniaudio'):
        framework=root+'Frameworks/'+name+'.framework/'
        assert ipa.getinfo(framework+name).file_size>0, name
    assert root+'Frameworks/TimbratuneEngine.framework/_CodeSignature/CodeResources' in names
    engine=plistlib.loads(ipa.read(root+'Frameworks/TimbratuneEngine.framework/Info.plist'))
    assert engine['CFBundleShortVersionString']+'.'+engine['CFBundleVersion']==sys.argv[4]
    for name in ('world.txt','onnxruntime.txt','onnxruntime-third-party.txt'):
        assert ipa.getinfo(root+'Weight/licenses/'+name).file_size>0, name
    assert b'@rpath/libSkiaSharp.framework/libSkiaSharp' in ipa.read(root+'SkiaSharp.dll')
    print(f"Verified Timbratune {sys.argv[2]} ({sys.argv[3]}) for iPhone and iPad, with the private framework and notices.")
PY
ditto -x -k "$final" "$engine_stage/check"
codesign --verify --deep --strict "$engine_stage/check/Payload/"*.app
echo "Verified app and nested signatures."

if [ "$upload" = true ]; then
  : "${ASC_KEY_ID:?ASC_KEY_ID is needed for --upload}" "${ASC_ISSUER_ID:?ASC_ISSUER_ID is needed for --upload}"
  # With the app's Apple ID (App Store Connect › the app › App Information › Apple ID, a number)
  # altool needn't look the app up by bundle id.
  if [ -n "${ASC_APP_ID:-}" ]; then
    version_args=(--apple-id "$ASC_APP_ID" --bundle-id "$(sed -n 's:.*<ApplicationId>\(.*\)</ApplicationId>.*:\1:p' "$root/src/Reyfen.Timbratune.iOS/Reyfen.Timbratune.iOS.csproj")" \
      --bundle-version "$build_number" --bundle-short-version-string "$version")
    cmd=(xcrun altool --upload-package "$final" --type ios "${version_args[@]}")
  else
    cmd=(xcrun altool --upload-app --type ios --file "$final")
  fi
  # Ask Apple for the processing result when supported by this Xcode.
  xcrun altool --help > "$engine_stage/altool-help" 2>&1 || true
  if grep -q -- '--wait' "$engine_stage/altool-help"; then
    cmd+=(--wait)
    echo "Waiting for App Store Connect processing after upload."
  fi
  # altool can report an error and still exit 0: its output decides.
  log="$engine_stage/upload.log"
  if ! "${cmd[@]}" --apiKey "$ASC_KEY_ID" --apiIssuer "$ASC_ISSUER_ID" 2>&1 | tee "$log" ||
     grep -qE '(^|[^A-Za-z])ERROR' "$log"; then
    echo "Upload FAILED (see altool's messages above)." >&2
    exit 1
  fi
  echo "Upload to App Store Connect completed."
fi
