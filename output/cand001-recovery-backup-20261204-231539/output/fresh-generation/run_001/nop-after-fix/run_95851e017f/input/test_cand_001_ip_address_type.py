import ipaddress
import pytest
import click
from click.testing import CliRunner


def get_ip_address_type():
    try:
        from click.types import IPAddressType
    except ImportError:
        pytest.fail("IPAddressType is not implemented")
    return IPAddressType


def test_ip_address_type_mutual_exclusive():
    """COVERS: AC1"""
    IPAddressType = get_ip_address_type()
    with pytest.raises(ValueError, match="v4_only and v6_only cannot both be True."):
        IPAddressType(v4_only=True, v6_only=True)


def test_ip_address_type_convert_valid():
    """COVERS: AC2"""
    IPAddressType = get_ip_address_type()
    t = IPAddressType()
    res_v4 = t.convert("192.168.1.1", None, None)
    assert isinstance(res_v4, ipaddress.IPv4Address)
    assert res_v4 == ipaddress.IPv4Address("192.168.1.1")

    res_v6 = t.convert("2001:db8::1", None, None)
    assert isinstance(res_v6, ipaddress.IPv6Address)
    assert res_v6 == ipaddress.IPv6Address("2001:db8::1")


def test_ip_address_type_convert_invalid_raises():
    """COVERS: AC3"""
    IPAddressType = get_ip_address_type()
    t = IPAddressType()
    for invalid in ["256.0.0.1", "invalid-ip", b"not-an-ip"]:
        with pytest.raises(click.BadParameter) as exc_info:
            t.convert(invalid, None, None)
        assert "is not a valid IP address" in str(exc_info.value)


def test_ip_address_type_v4_only():
    """COVERS: AC4"""
    IPAddressType = get_ip_address_type()
    t = IPAddressType(v4_only=True)
    assert t.name == "IPv4 address"
    res = t.convert("192.168.1.1", None, None)
    assert res == ipaddress.IPv4Address("192.168.1.1")

    with pytest.raises(click.BadParameter) as exc_info:
        t.convert("2001:db8::1", None, None)
    assert "is not a valid IPv4 address" in str(exc_info.value)


def test_ip_address_type_v6_only():
    """COVERS: AC5"""
    IPAddressType = get_ip_address_type()
    t = IPAddressType(v6_only=True)
    assert t.name == "IPv6 address"
    res = t.convert("2001:db8::1", None, None)
    assert res == ipaddress.IPv6Address("2001:db8::1")

    with pytest.raises(click.BadParameter) as exc_info:
        t.convert("192.168.1.1", None, None)
    assert "is not a valid IPv6 address" in str(exc_info.value)


def test_ip_address_type_object_inputs():
    """COVERS: AC6"""
    IPAddressType = get_ip_address_type()
    t_any = IPAddressType()
    addr_v4 = ipaddress.IPv4Address("10.0.0.1")
    addr_v6 = ipaddress.IPv6Address("fe80::1")

    assert t_any.convert(addr_v4, None, None) is addr_v4
    assert t_any.convert(addr_v6, None, None) is addr_v6

    t_v4 = IPAddressType(v4_only=True)
    assert t_v4.convert(addr_v4, None, None) is addr_v4
    with pytest.raises(click.BadParameter):
        t_v4.convert(addr_v6, None, None)

    t_v6 = IPAddressType(v6_only=True)
    assert t_v6.convert(addr_v6, None, None) is addr_v6
    with pytest.raises(click.BadParameter):
        t_v6.convert(addr_v4, None, None)


def test_ip_address_type_exports_and_cli():
    """COVERS: AC7"""
    assert hasattr(click, "IPAddressType")
    assert hasattr(click.types, "IPAddressType")

    @click.command()
    @click.option("--ip", type=click.IPAddressType())
    def cli(ip):
        click.echo(f"{type(ip).__name__}:{ip}")

    runner = CliRunner()
    result = runner.invoke(cli, ["--ip", "127.0.0.1"])
    assert result.exit_code == 0
    assert "IPv4Address:127.0.0.1" in result.output

    result_err = runner.invoke(cli, ["--ip", "bad-ip"])
    assert result_err.exit_code == 2
    assert "is not a valid IP address" in result_err.output
