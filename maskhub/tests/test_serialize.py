from maskhub import serialize


def test_serialize(mask):
    """Test that serializing a mask works as intended"""
    output = serialize.serialize_model(mask)
    assert output["name"] == "testmask"
    assert output["device_groups"] == [1, 2]
    assert output["project"]["name"] == "testproject"
    assert len(output["cells"]) > 2
