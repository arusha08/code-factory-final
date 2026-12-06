import ipaddress
import pytest
import click
import click.types
from click.testing import CliRunner

def test_ipaddress_ipv4_conversion():
    """COVERS: AC1"""
    ip_type = click.IPAddress(ipv4=True, ipv6=True)
    result = ip_type.convert('192.168.1.1', None, None)
    assert isinstance(result, ipaddress.IPv4Address)
    assert result == ipaddress.IPv4Address('192.168.1.1')

def test_ipaddress_ipv6_conversion():
    """COVERS: AC2"""
    ip_type = click.IPAddress(ipv4=True, ipv6=True)
    result = ip_type.convert('2001:db8::1', None, None)
    assert isinstance(result, ipaddress.IPv6Address)
    assert result == ipaddress.IPv6Address('2001:db8::1')

def test_ipaddress_invalid_string_raises_bad_parameter():
    """COVERS: AC3"""
    ip_type = click.IPAddress()
    with pytest.raises(click.BadParameter) as exc_info:
        ip_type.convert('invalid-ip-string', None, None)
    assert 'not a valid IP address' in str(exc_info.value)

def test_ipaddress_disallowed_version_raises_bad_parameter():
    """COVERS: AC4"""
    ipv4_only = click.IPAddress(ipv4=True, ipv6=False)
    with pytest.raises(click.BadParameter) as exc_info:
        ipv4_only.convert('2001:db8::1', None, None)
    assert 'IPv6 address, which is not allowed' in str(exc_info.value)

    ipv6_only = click.IPAddress(ipv4=False, ipv6=True)
    with pytest.raises(click.BadParameter) as exc_info:
        ipv6_only.convert('192.168.1.1', None, None)
    assert 'IPv4 address, which is not allowed' in str(exc_info.value)

def test_ipaddress_preconstructed_objects():
    """COVERS: AC5"""
    addr_v4 = ipaddress.IPv4Address('10.0.0.1')
    addr_v6 = ipaddress.IPv6Address('::1')

    ip_type = click.IPAddress(ipv4=True, ipv6=True)
    assert ip_type.convert(addr_v4, None, None) is addr_v4
    assert ip_type.convert(addr_v6, None, None) is addr_v6

    ipv4_disallowed = click.IPAddress(ipv4=False, ipv6=True)
    with pytest.raises(click.BadParameter):
        ipv4_disallowed.convert(addr_v4, None, None)

    ipv6_disallowed = click.IPAddress(ipv4=True, ipv6=False)
    with pytest.raises(click.BadParameter):
        ipv6_disallowed.convert(addr_v6, None, None)

def test_ipaddress_both_disabled_raises_value_error():
    """COVERS: AC6"""
    with pytest.raises(ValueError, match='At least one of ipv4 or ipv6 must be True.'):
        click.IPAddress(ipv4=False, ipv6=False)

    with pytest.raises(ValueError):
        click.types.IPAddress(ipv4=False, ipv6=False)

def test_ipaddress_exports_and_cli_integration():
    """COVERS: AC7"""
    assert hasattr(click, 'IPAddress')
    assert hasattr(click.types, 'IPAddress')

    @click.command()
    @click.option('--ip', type=click.IPAddress())
    def cli(ip):
        click.echo(f'{type(ip).__name__}:{ip}')

    runner = CliRunner()
    result = runner.invoke(cli, ['--ip', '10.1.1.1'])
    assert result.exit_code == 0
    assert 'IPv4Address:10.1.1.1' in result.output

    result_invalid = runner.invoke(cli, ['--ip', 'bad-ip'])
    assert result_invalid.exit_code != 0
    assert 'not a valid IP address' in result_invalid.output
