from maskhub.mes.queries import execute_mes_query


def get_chips_from_mes(date_threshold: str) -> dict:
    query = """
    SELECT
        COALESCE( ParentContainer.ContainerName, DieContainer.psiVendorSN ) AS wafer_id,
        LEFT( DieContainer.psiDieCoordinates, CHARINDEX( ',', DieContainer.psiDieCoordinates) - 1 ) AS die_x,
        RIGHT( DieContainer.psiDieCoordinates,
            LEN( DieContainer.psiDieCoordinates ) - CHARINDEX( ',', DieContainer.psiDieCoordinates ) ) AS die_y,
        DieContainer.psiChipId AS subdie_mes_id,
        ParentProduct.ModelNumber AS mh_mask_id,
        CASE WHEN DieContainer.Status = 1 THEN 'Active'
            WHEN DieContainer.Status = 2 THEN 'Closed'
            WHEN DieContainer.Status = 3 THEN 'Shipped'
            WHEN DieContainer.Status = 4 THEN 'Issued'
            WHEN DieContainer.Status = 5 THEN 'psiShipped'
            ELSE 'Unknown Status' END AS chip_status,
        C1.ContainerName AS subassembly_name
    FROM Cammes.Container AS DieContainer
        LEFT JOIN cammes.Container C1 ON DieContainer.IssuedToContainerId = C1.ContainerId
        JOIN Cammes.Product ON Product.ProductId = DieContainer.ProductId
        JOIN Cammes.ProductBase ON ProductBase.ProductBaseId = Product.ProductBaseId
        LEFT JOIN Cammes.Container AS ParentContainer ON ParentContainer.ContainerId = DieContainer.psiParentWaferId
        LEFT JOIN Cammes.Product AS ParentProduct ON ParentProduct.ProductId = ParentContainer.ProductId
    WHERE ProductBase.productname LIKE '%-Chip'
    AND ProductBase.ProductName NOT LIKE 'X-%'
    AND DieContainer.ContainerName NOT LIKE 'X-%'
    AND DieContainer.LastActivityDate > %s
    AND ParentProduct.ModelNumber IS NOT NULL
    AND DieContainer.psiChipId IS NOT NULL
    """
    return execute_mes_query(query, (date_threshold))
