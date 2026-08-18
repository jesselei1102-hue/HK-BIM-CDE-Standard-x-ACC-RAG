"""Compatibility re-export.

Your BEP compliance plan references `acc_ops/aecdm_graphql.py`.
The actual implementation lives in `acc_ops/aecd_graphql.py`.
"""

from .aecd_graphql import AECDMGraphqlClient, AecGraphQLError

__all__ = ["AECDMGraphqlClient", "AecGraphQLError"]

