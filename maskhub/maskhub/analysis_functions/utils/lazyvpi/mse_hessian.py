from collections.abc import Callable

import numpy as np


def mse_hessian_approximation(fun: Callable, t: np.ndarray, p: np.ndarray, delta_p: float = 1e-8):
    r"""
    Calculate a Hessian approximation for the MSE of fun(t, *p) - data.

    $$
        \frac{\partial^2}{\partial p_i \, \partial p_j} \textrm{MSE} =
          \frac{2}{N} \sum_{k=1}^N
          \frac{\partial f(t_k, \mathbf{p})}{\partial p_i}
          \frac{\partial f(t_k, \mathbf{p})}{\partial p_j}.
    $$
    """

    # Calculate the gradient of fun

    gradients = []

    for ii in range(len(p)):
        p_lo = p.copy()
        p_lo[ii] -= 0.5 * delta_p
        p_hi = p.copy()
        p_hi[ii] += 0.5 * delta_p

        f_hi = fun(t, *p_hi)
        f_lo = fun(t, *p_lo)

        gradients.append((f_hi - f_lo) / delta_p)

    # Calculate the Hessian approximation

    hessian = np.zeros((len(p), len(p)))
    for ii in range(len(p)):
        for jj in range(len(p)):
            hessian[ii, jj] = (2 / len(t)) * np.dot(gradients[ii], gradients[jj])

    return hessian


def ellipsoid_extremal_points(spd_matrix: np.ndarray, level: float = 1.0) -> np.ndarray:
    """
    Return the points x on the surface of an ellipsoid which maximize x[0], x[1], x[2]...
    (These points lie on the axis aligned bounding box of the ellipsoid.)

    The ellipsoid is the set of points x such that
        x.T @ spd_matrix @ x = level
    where level is 1.0 by default. At some point on the ellipsoid, x[0] is as large as it
    can ever be; at another point, x[1] is as large as it can ever be, and so on. There
    is one extremal point per dimension. This function returns them all.

    Args:
        spd_matrix: a symmetric matrix
        level: the level set parameter
    Returns:
        each extremal point, as row vectors
    """

    A = np.linalg.inv(spd_matrix)
    scalars = np.sqrt(level / np.diag(A))

    extremal_points_as_columns = A @ np.diag(scalars)
    # for p in extremal_points.T:
    #     value = p.T @ spd_matrix @ p

    return extremal_points_as_columns.T


def ellipsoid_half_widths(spd_matrix: np.ndarray, level: float = 1.0) -> np.ndarray:
    """
    Return the half size of the bounding box of an n-dimensional ellipsoid.

    The ellipsoid is the set of points x such that
        x.T @ spd_matrix @ x = level
    where level is 1.0 by default.

    Args:
        spd_matrix: a symmetric matrix
        level: the level set parameter
    Returns:
        the half size of the ellipsoid in each Cartesian direction
    """

    extremal_points = ellipsoid_extremal_points(spd_matrix, level)
    return np.diag(extremal_points)
