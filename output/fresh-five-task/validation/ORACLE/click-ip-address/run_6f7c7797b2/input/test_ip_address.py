import ipaddress
import pytest
import click
from click.testing import CliRunner


def test_ipaddress_ipv4_conversion() -> None:
    """COVERS: AC1"""
    param_type = click.IPAddress(ipv4=True, ipv6=True)
    res = param_type.convert('192.168.1.1', None, None)
    assert isinstance(res, ipaddress.IPv4Address)
    assert res == ipaddress.IPv4Address('192.168.1.1')


def test_ipaddress_ipv6_conversion() -> None:
    """COVERS: AC2"""
    param_type = click.IPAddress(ipv4=True, ipv6=True)
    res = param_type.convert('2001:db8::1', None, None)
    assert isinstance(res, ipaddress.IPv6Address)
    assert res == ipaddress.IPv6Address('2001:db8::1')


def test_ipaddress_invalid_string() -> None:
    """COVERS: AC3"""
    param_type = click.IPAddress()
    with pytest.raises(click.BadParameter) as exc_info:
        param_type.convert('invalid-ip-string', None, None)
    assert 'not a valid IP address' in str(exc_info.value)


def test_ipaddress_restrictions() -> None:
    """COVERS: AC4"""
    type_no_ipv4 = click.IPAddress(ipv4=False, ipv6=True)
    with pytest.raises(click.BadParameter) as exc_info1:
        type_no_ipv4.convert('192.168.1.1', None, None)
    assert 'IPv4 address, which is not allowed' in str(exc_info1.value)

    type_no_ipv6 = click.IPAddress(ipv4=True, ipv6=False)
    with pytest.raises(click.BadParameter) as exc_info2:
        type_no_ipv6.convert('2001:db8::1', None, None)
    assert 'IPv6 address, which is not allowed' in str(exc_info2.value)


def test_ipaddress_preconstructed_objects() -> None:
    """COVERS: AC5"""
    ip4 = ipaddress.IPv4Address('10.0.0.1')
    ip6 = ipaddress.IPv6Address('fe80::1')

    # Permitted configurations
    t_all = click.IPAddress(ipv4=True, ipv6=True)
    assert t_all.convert(ip4, None, None) is ip4
    assert t_all.convert(ip6, None, None) is ip6

    # Disallowed configurations
    t_only_6 = click.IPAddress(ipv4=False, ipv6=True)
    with pytest.raises(click.BadParameter):
        t_only_6.convert(ip4, None, None)

    t_only_4 = click.IPAddress(ipv4=True, ipv6=False)
    with pytest.raises(click.BadParameter):
        t_only_4.convert(ip6, None, None)


def test_ipaddress_init_validation() -> None:
    """COVERS: AC6"""
    with pytest.raises(ValueError) as exc_info:
        click.IPAddress(ipv4=False, ipv6=False)
    assert 'At least one of ipv4 or ipv6 must be True' in str(exc_info.value)


def test_ipaddress_exports_and_cli() -> None:
    """COVERS: AC7"""
    # Check exports
    assert hasattr(click, 'IPAddress')
    assert hasattr(click.types, 'IPAddress')
    assert click.IPAddress is click.types.IPAddress
    assert issubclass(click.IPAddress, click.ParamType)

    @click.command()
    @click.option('--ip', type=click.IPAddress())
    def cli(ip: Any) -> None:
        click.echo(f'{type(ip).__name__}:{ip}')

    runner = CliRunner()
    result = runner.invoke(cli, ['--ip', '127.0.0.1'])
    assert result.exit_code == 0
    assert 'IPv4Address:127.0.0.1' in result.output

    result_err = runner.invoke(cli, ['--ip', 'bad-ip'])
    assert result_err.exit_code == 2
    assert 'not a valid IP address' in result_err.output
