# IPAddressType Parameter Type for IPv4 and IPv6 Address Validation

Click applications frequently accept IP addresses as command-line parameters. Add a built-in `IPAddressType` parameter type for validating and converting IPv4 and IPv6 inputs.

## Required behavior

Implement `IPAddressType` in `src/click/types.py` and make it publicly importable from both `click.types` and `click`.

Constructor: `IPAddressType(v4_only: bool = False, v6_only: bool = False) -> None`.

- If both flags are True, raise `ValueError` with message `v4_only and v6_only cannot both be True.`
- Its name is `IPv4 address`, `IPv6 address`, or `IP address`, according to the selected flags.
- Implement `convert(self, value, param, ctx)` using only the standard-library `ipaddress` module.
- Accept strings, bytes, and pre-instantiated IPv4Address or IPv6Address objects.
- Parse strings and bytes with `ipaddress.ip_address` and return address objects.
- Return pre-instantiated address objects directly when they satisfy the selected version constraint.
- Reject addresses that violate v4_only or v6_only.
- For invalid inputs and version mismatches, call `self.fail(f"{value!r} is not a valid {self.name}.", param, ctx)`.
- Convert parsing ValueError and TypeError exceptions into Click parameter errors using `self.fail`.

## Acceptance criteria

1. Enabling both version flags raises ValueError.
2. Unrestricted conversion correctly returns IPv4Address and IPv6Address objects.
3. Invalid IP values raise click.BadParameter with the expected error message.
4. IPv4-only mode accepts IPv4 and rejects IPv6.
5. IPv6-only mode accepts IPv6 and rejects IPv4.
6. Pre-instantiated address objects are returned directly when valid and rejected when they violate the version constraint.
7. The type is importable from both click and click.types and works as a Click CLI parameter type.

## Constraints

- Use only the Python standard-library ipaddress module.
- Follow Click ParamType conventions and use self.fail for invalid values.
- Tests must pass with warnings treated as errors.
