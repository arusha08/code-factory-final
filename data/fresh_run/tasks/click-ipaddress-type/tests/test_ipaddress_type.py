import ipaddress
import pytest
import click
from click.testing import CliRunner


def test_imports_and_exports():
    """COVERS: AC6"""
    from click.types import IPAddressType, IP_ADDRESS

    assert click.IPAddressType is IPAddressType
    assert click.IP_ADDRESS is IP_ADDRESS
    assert isinstance(IP_ADDRESS, IPAddressType)
    assert IPAddressType.name == "ip_address"
    assert IP_ADDRESS.name == "ip_address"


def test_convert_valid_ip_strings():
    """COVERS: AC1"""
    from click.types import IPAddressType, IP_ADDRESS

    ip_type = IPAddressType()

    v4 = ip_type.convert("192.168.1.1", None, None)
    assert isinstance(v4, ipaddress.IPv4Address)
    assert v4 == ipaddress.IPv4Address("192.168.1.1")

    v6 = ip_type.convert("::1", None, None)
    assert isinstance(v6, ipaddress.IPv6Address)
    assert v6 == ipaddress.IPv6Address("::1")

    v4_singleton = IP_ADDRESS.convert("192.168.1.1", None, None)
    assert v4_singleton == ipaddress.IPv4Address("192.168.1.1")

    v6_singleton = IP_ADDRESS.convert("::1", None, None)
    assert v6_singleton == ipaddress.IPv6Address("::1")

    @click.command()
    @click.option("--ip", type=click.IP_ADDRESS)
    def cli(ip):
        click.echo(f"TYPE:{type(ip).__name__} VAL:{ip}")

    runner = CliRunner()
    res_v4 = runner.invoke(cli, ["--ip", "192.168.1.1"])
    assert res_v4.exit_code == 0
    assert "TYPE:IPv4Address VAL:192.168.1.1" in res_v4.output

    res_v6 = runner.invoke(cli, ["--ip", "::1"])
    assert res_v6.exit_code == 0
    assert "TYPE:IPv6Address VAL:::1" in res_v6.output


def test_convert_invalid_ip_strings():
    """COVERS: AC2"""
    from click.types import IPAddressType, IP_ADDRESS

    invalid_ips = ["256.0.0.1", "1.2.3", "not-an-ip"]

    for val in invalid_ips:
        with pytest.raises(click.BadParameter):
            IP_ADDRESS.convert(val, None, None)

        with pytest.raises(click.BadParameter):
            IPAddressType().convert(val, None, None)

    @click.command()
    @click.option("--ip", type=click.IP_ADDRESS)
    def cli(ip):
        click.echo(f"IP:{ip}")

    runner = CliRunner()
    for val in invalid_ips:
        res = runner.invoke(cli, ["--ip", val])
        assert res.exit_code == 2
        assert "Invalid value for '--ip'" in res.output or "not a valid IP address" in res.output


def test_ipv4_ipv6_flags():
    """COVERS: AC3"""
    from click.types import IPAddressType

    ipv4_only = IPAddressType(ipv4=True, ipv6=False)
    ipv6_only = IPAddressType(ipv4=False, ipv6=True)

    v4_res = ipv4_only.convert("192.168.1.1", None, None)
    assert v4_res == ipaddress.IPv4Address("192.168.1.1")

    with pytest.raises(click.BadParameter):
        ipv4_only.convert("::1", None, None)

    v6_res = ipv6_only.convert("::1", None, None)
    assert v6_res == ipaddress.IPv6Address("::1")

    with pytest.raises(click.BadParameter):
        ipv6_only.convert("192.168.1.1", None, None)

    @click.command()
    @click.option("--v4", type=IPAddressType(ipv4=True, ipv6=False))
    @click.option("--v6", type=IPAddressType(ipv4=False, ipv6=True))
    def cli(v4, v6):
        pass

    runner = CliRunner()
    res1 = runner.invoke(cli, ["--v4", "::1"])
    assert res1.exit_code == 2

    res2 = runner.invoke(cli, ["--v6", "192.168.1.1"])
    assert res2.exit_code == 2


def test_init_both_false_raises():
    """COVERS: AC4"""
    from click.types import IPAddressType

    with pytest.raises(ValueError, match=r"^At least one of ipv4 or ipv6 must be True\.$"):
        IPAddressType(ipv4=False, ipv6=False)


def test_existing_ipaddress_objects():
    """COVERS: AC5"""
    from click.types import IPAddressType

    v4_obj = ipaddress.IPv4Address("192.168.1.1")
    v6_obj = ipaddress.IPv6Address("::1")

    dual_type = IPAddressType(ipv4=True, ipv6=True)
    assert dual_type.convert(v4_obj, None, None) is v4_obj
    assert dual_type.convert(v6_obj, None, None) is v6_obj

    ipv4_only = IPAddressType(ipv4=True, ipv6=False)
    assert ipv4_only.convert(v4_obj, None, None) is v4_obj
    with pytest.raises(click.BadParameter):
        ipv4_only.convert(v6_obj, None, None)

    ipv6_only = IPAddressType(ipv4=False, ipv6=True)
    assert ipv6_only.convert(v6_obj, None, None) is v6_obj
    with pytest.raises(click.BadParameter):
        ipv6_only.convert(v4_obj, None, None)
