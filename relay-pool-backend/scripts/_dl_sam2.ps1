$ErrorActionPreference='Stop'
$base='https://huggingface.co/onnx-community/sam2.1-hiera-tiny-ONNX/resolve/main'
$dir='E:\apps\project\dsh-test\dsh-plugin-canvas-workbench\sam2model'
New-Item -ItemType Directory -Force -Path $dir | Out-Null
$files=@(
 'config.json',
 'preprocessor_config.json',
 'processor_config.json',
 'onnx/vision_encoder_quantized.onnx',
 'onnx/vision_encoder_quantized.onnx_data',
 'onnx/prompt_encoder_mask_decoder_quantized.onnx',
 'onnx/prompt_encoder_mask_decoder_quantized.onnx_data'
)
foreach($f in $files){
  $dest=Join-Path $dir ($f -replace '/','\')
  $pd=Split-Path $dest -Parent
  New-Item -ItemType Directory -Force -Path $pd | Out-Null
  $sw=[System.Diagnostics.Stopwatch]::StartNew()
  curl.exe -sL --max-time 180 -o $dest "$base/$f"
  $sw.Stop()
  $sz=if(Test-Path $dest){(Get-Item $dest).Length}else{0}
  "DOWN $f bytes=$sz sec=$([math]::Round($sw.Elapsed.TotalSeconds,1))"
}
