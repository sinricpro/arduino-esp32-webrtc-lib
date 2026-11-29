"""Compile the distributed Doorbell example for each board, and the P4 example; never uploads."""
from pathlib import Path
import os
import shutil
import subprocess
import argparse
import re
from build_config import (add_core_argument, library_dir, workspace, verify_archive, data_dir,
                          profile, TARGETS)
cli = os.environ.get('ARDUINO_CLI') or shutil.which('arduino-cli') or str(
    Path(os.environ['LOCALAPPDATA']) / 'Programs/Arduino IDE/resources/app/lib/backend/resources/arduino-cli.exe')
parser = argparse.ArgumentParser(description=__doc__)
add_core_argument(parser)
options = parser.parse_args()
# The checkout carries no archives to link against, so always compile the staged library.
library = library_dir(options.core_version)
build_root = workspace(options.core_version) / 'compile'
for target in TARGETS:
    verify_archive(options.core_version, target)
boards = [
    ('xiao', 2, 'XIAO_ESP32S3:PSRAM=opi'),
    ('esp-eye', 1, 'esp32:PSRAM=enabled,PartitionScheme=huge_app'),
    ('freenove', 3, 'esp32s3:PSRAM=opi,FlashSize=8M,PartitionScheme=huge_app'),
    ('m5camera-a', 4, 'esp32:PSRAM=enabled,PartitionScheme=huge_app'),
    ('m5camera-b', 5, 'esp32:PSRAM=enabled,PartitionScheme=huge_app'),
    ('ai-thinker', 6, 'esp32:PSRAM=enabled,PartitionScheme=huge_app'),
    ('wrover-kit', 7, 'esp32:PSRAM=enabled,PartitionScheme=huge_app'),
    ('s3-wroom', 8, 'esp32s3:PSRAM=opi,FlashSize=8M,PartitionScheme=huge_app'),
    ('s3-goouuu', 9, 'esp32s3:PSRAM=opi,FlashSize=8M,PartitionScheme=huge_app'),
    ('lilygo-camera', 10, 'esp32:PSRAM=enabled,PartitionScheme=huge_app'),
]
for name, board_profile, fqbn in boards:
    path = build_root / ('matrix-' + name)
    path.mkdir(parents=True, exist_ok=True)
    # Select the board in the sketch, so identical core builds can share Arduino's cache.
    sketch = build_root / 'sketches' / name / 'Doorbell'
    shutil.copytree(library / 'examples/Doorbell', sketch, dirs_exist_ok=True)
    settings = sketch / 'Settings.h'
    settings.write_text(re.sub(r'#define DOORBELL_BOARD BOARD_\w+',
                              f'#define DOORBELL_BOARD {board_profile}', settings.read_text()))
    args = [str(cli), 'compile', '--fqbn', 'esp32:esp32:' + fqbn, '--library', str(library),
            '--build-path', str(path), str(sketch)]
    print('Compiling', name, flush=True)
    log_path = path.parent / (path.name + '.log')
    with log_path.open('w') as log:
        result = subprocess.run(args, stdout=log, stderr=subprocess.STDOUT)
    if result.returncode:
        print(log_path.read_text()); raise SystemExit(result.returncode)
    print(log_path.read_text(), flush=True)

# The P4 example, once per chip variant: they share one archive but not the SDK it links against.
# Cores before 3.3.11 ship neither esp_cam_sensor nor the hardware H.264 encoder for the P4.
p4_variants = ('prev3', 'postv3') if tuple(map(int, options.core_version.split('.'))) >= (3, 3, 11) else ()
P4_SDKS = {'prev3': 'esp32p4_es-libs', 'postv3': 'esp32p4-libs'}
CSI_GUARD = 'cannot open the ESP32-P4 camera'


def csi_broken(variant):
    """Mirror the esp_camera.h guard, so an affected core must fail with that error, not link."""
    sdkconfig = (data_dir() / 'packages/esp32/tools' / P4_SDKS[variant] /
                 profile(options.core_version)['sdk_version'] / 'qio_qspi/include/sdkconfig.h').read_text()
    return ('#define CONFIG_DW_GDMA_ISR_IRAM_SAFE 1' in sdkconfig and
            '#define CONFIG_CAM_CTLR_MIPI_CSI_ISR_CACHE_SAFE 1' not in sdkconfig)


for variant in p4_variants:
    path = build_root / ('p4-' + variant)
    path.mkdir(parents=True, exist_ok=True)
    print('Compiling SinricProCameraP4', variant, flush=True)
    log_path = build_root / ('p4-' + variant + '.log')
    with log_path.open('w') as log:
        result = subprocess.run([str(cli), 'compile', '--fqbn',
            f'esp32:esp32:esp32p4:ChipVariant={variant},PSRAM=enabled,PartitionScheme=huge_app',
            '--library', str(library), '--build-path', str(path),
            str(library / 'examples/SinricProCameraP4')], stdout=log, stderr=subprocess.STDOUT)
    output = log_path.read_text()
    print(output, flush=True)
    if csi_broken(variant):
        if not result.returncode or CSI_GUARD not in output:
            raise SystemExit(f'{variant}: expected the CSI guard to stop this core\'s build')
        print(f'{variant}: stopped by the CSI guard, as expected', flush=True)
    elif result.returncode:
        raise SystemExit(result.returncode)

# The diagnostic sketch also uses the camera and public peer API.
path = build_root / 'hardwarecheck'
path.mkdir(parents=True, exist_ok=True)
with (build_root / 'hardwarecheck.log').open('w') as log:
    result = subprocess.run([str(cli), 'compile', '--fqbn',
        'esp32:esp32:esp32:PSRAM=enabled,PartitionScheme=huge_app',
        '--library', str(library), '--build-path', str(path),
        str(library / 'examples/HardwareCheck')], stdout=log, stderr=subprocess.STDOUT)
print((build_root / 'hardwarecheck.log').read_text(), flush=True)
raise SystemExit(result.returncode)
