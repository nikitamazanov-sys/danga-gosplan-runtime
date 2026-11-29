"""Download official pinned models during build; no user documents are used."""
from pathlib import Path
import urllib.request, tarfile, hashlib
root=Path("public/models")
root.mkdir(parents=True,exist_ok=True)
models=[
 ("PP-OCRv5_mobile_det","e6f4fa85f00e168c862bc462aebca69eef9b3d3d",None),
 ("cyrillic_PP-OCRv5_mobile_rec","2cef88145434beb8afa9dd82d77d799eb1ad7b29","5371ee1ddaa7983cc62d0818d99e982b6804638c85e4f960d59a574094e172e5")
]
for name,rev,expected in models:
    folder=Path(".model-cache")/name
    folder.mkdir(parents=True,exist_ok=True)
    for filename in ["inference.onnx","inference.yml"]:
        url=f"https://huggingface.co/PaddlePaddle/{name}_onnx/resolve/{rev}/{filename}"
        with urllib.request.urlopen(url,timeout=90) as response:
            data=response.read(32*1024*1024+1)
        assert 0<len(data)<=32*1024*1024
        if filename.endswith(".onnx"):
            assert len(data)>1000000
            if expected: assert hashlib.sha256(data).hexdigest()==expected
        else: assert f"model_name: {name}".encode() in data
        (folder/filename).write_bytes(data)
    with tarfile.open(root/(name+".tar"),"w",format=tarfile.USTAR_FORMAT) as tar:
        for filename in ["inference.onnx","inference.yml"]:
            tar.add(folder/filename,arcname=filename)
    print("Prepared",name)
