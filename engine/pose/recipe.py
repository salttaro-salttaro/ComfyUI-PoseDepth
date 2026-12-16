SIZE = (1536, 2048)
EDITOR_SIZES = {"portrait": SIZE, "landscape": (2048, 1562)}


def output_size(scene):
    return EDITOR_SIZES[scene.get("format", "portrait")]
