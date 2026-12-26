"""Check the actual Windows account folder and database permissions at each open."""


def permitted(owner, user, grants):
    # SYSTEM, built-in administrators and OWNER RIGHTS are the principals
    # used by CPython's Windows mkdir(0700). Never trust an arbitrary owner.
    trusted = {user, "S-1-5-18", "S-1-5-32-544", "S-1-3-4"}
    return owner == user and bool(grants) and all(sid in trusted for sid in grants)


def require_private(path):
    import win32api
    import win32con
    import win32security as security

    try:
        token = security.OpenProcessToken(win32api.GetCurrentProcess(), win32con.TOKEN_QUERY)
        user, _ = security.GetTokenInformation(token, security.TokenUser)
        descriptor = security.GetFileSecurity(
            str(path), security.OWNER_SECURITY_INFORMATION | security.DACL_SECURITY_INFORMATION
        )
        sid = security.ConvertSidToStringSid
        owner = descriptor.GetSecurityDescriptorOwner()
        acl = descriptor.GetSecurityDescriptorDacl()
        grants = []
        if acl is not None:
            for i in range(acl.GetAceCount()):
                entry = acl.GetAce(i)
                # Accept only the simple allow entries in a private directory.
                if entry[0][0] != security.ACCESS_ALLOWED_ACE_TYPE:
                    raise PermissionError("Unexpected SolarLab access rule.")
                grants.append(sid(entry[2]))
        if owner is None or not permitted(sid(owner), sid(user), grants):
            raise PermissionError("Unsafe Windows account folder or database permissions.")
    except win32api.error:
        raise PermissionError("Cannot verify SolarLab account permissions.") from None
