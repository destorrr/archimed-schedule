from io import BytesIO
from PIL import Image
import pytest
from app.display_logo import sanitize_logo,MAX_BYTES

def test_logo():
    out=BytesIO()
    Image.new("RGB",(800,400),"red").save(out,format="JPEG")
    result=sanitize_logo(out.getvalue())
    with Image.open(BytesIO(result)) as image:
        assert image.format=="PNG" and image.size==(600,300)

@pytest.mark.parametrize("raw",[b"<svg/>",b"",b"x"*(MAX_BYTES+1)])
def test_bad_logo(raw):
    with pytest.raises(ValueError): sanitize_logo(raw)
