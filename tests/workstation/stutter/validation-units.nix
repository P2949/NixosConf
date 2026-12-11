# The host declares Stutter's validation units itself. Every service directive of the pinned
# product templates must be what the host declares, and the host may add only what is listed here.
{
  pkgs,
  desktopSystem,
  stutterSource,
}:
let
  inherit (pkgs) lib;
  # Host paths the suites write under, and the activation policy: neither is the product's to set.
  hostOnly = [ "ReadWritePaths" ];
  directives =
    name:
    let
      lines = lib.splitString "\n" (builtins.readFile "${stutterSource}/packaging/systemd/${name}");
      section =
        lib.foldl'
          (
            state: line:
            if lib.hasPrefix "[" line then
              state // { inside = line == "[Service]"; }
            else if state.inside && builtins.match "[A-Za-z]+=.*" line != null then
              let
                parts = builtins.match "([A-Za-z]+)=(.*)" line;
              in
              state
              // {
                found = state.found // {
                  ${builtins.elemAt parts 0} = builtins.elemAt parts 1;
                };
              }
            else
              state
          )
          {
            inside = false;
            found = { };
          }
          lines;
    in
    section.found;
  # How systemd reads a value either side writes: booleans have several spellings and lists
  # are space separated.
  normal =
    value:
    if builtins.isBool value then
      (if value then "yes" else "no")
    else if builtins.isList value then
      lib.concatStringsSep " " value
    else if value == "true" then
      "yes"
    else if value == "false" then
      "no"
    else
      toString value;
  differences =
    name:
    let
      unit = desktopSystem.config.systemd.services.${lib.removeSuffix ".service" name};
      declared = removeAttrs unit.serviceConfig hostOnly;
      packaged = directives name;
      keys = lib.unique (builtins.attrNames declared ++ builtins.attrNames packaged);
    in
    assert packaged != { };
    assert !unit.restartIfChanged;
    builtins.filter (
      key: !(declared ? ${key} && packaged ? ${key}) || normal declared.${key} != normal packaged.${key}
    ) keys;
  report = lib.genAttrs [
    "stutter-validation-runner.service"
    "stutter-validation-resume.service"
  ] differences;
in
assert lib.assertMsg (lib.all (list: list == [ ]) (
  builtins.attrValues report
)) "validation units differ from the pinned templates: ${builtins.toJSON report}";
pkgs.runCommand "check-stutter-validation-units" { } ''
  touch "$out"
''
