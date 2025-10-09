from flask import current_app


def container_all_details_query() -> str:
    query = """
            SELECT
                c.ContainerName AS ContainerName,
                l.LocationName as ContainerLocation,
                c1.ContainerName AS CarrierID,
                l1.LocationName as CarrierLocation,
                wb.WorkflowName AS 'Workflow Name',
                ws.WorkflowStepName AS 'Current Workflow Step',
                CASE C.Status
                    WHEN 1 THEN 'Active'
                    WHEN 2 THEN 'Closed'
                    WHEN 3 THEN 'Shipped'
                    WHEN 4 THEN 'Issued'
                    ELSE CONCAT( 'Undefined Value = ', C.Status)
                    END AS Status,
                cs.psiCarrierPosition AS Slot,
                c.psiVendorName AS Fab,
                pb.ProductName AS Product,
                c.psiVendorLotId AS VendorLotId,
                c.psiVendorSN AS VendorSN
            FROM cammes.Container c
            INNER JOIN cammes.CurrentStatus cs
                ON cs.CurrentStatusId=c.CurrentStatusId
            LEFT JOIN cammes.container c1
                ON c1.ContainerId = cs.psiCarrierId
            LEFT JOIN cammes.Location l
                ON l.LocationId=cs.LocationId
            LEFT JOIN cammes.CurrentStatus cs1
                ON (
                    cs1.CurrentStatusId=c1.CurrentStatusId OR
                    c1.psiGelpackId=c1.ContainerId or c1.psiTrayId=c1.ContainerId
                )
            LEFT JOIN cammes.[Location] L1
                ON L1.LocationId=cs1.LocationId
            LEFT JOIN cammes.WorkflowStep ws
                ON ws.WorkflowStepId=cs.WorkflowStepId
            LEFT JOIN cammes.Workflow w
                ON ws.WorkflowId=w.WorkflowId
            LEFT JOIN cammes.WorkflowBase wb
                ON w.WorkflowBaseId = wb.WorkflowBaseId
            INNER JOIN cammes.Product p
                ON p.ProductId=C.ProductId
            INNER JOIN cammes.ProductBase pb
                ON pb.ProductBaseId=p.ProductBaseId
            WHERE c.ContainerName IN %s
            ORDER BY CarrierID, Slot
            """
    return query


def carrier_all_details_query() -> str:
    query = """
            SELECT
                c1.ContainerName      AS CarrierID,
                c.ContainerName      AS WaferID,
                l.LocationName       AS Location,
                cs.psiCarrierPosition AS Slot,
                c.psiVendorName      AS Fab,
                pb.ProductName        AS Product,
                c.psiVendorLotId     AS VendorLotId,
                c.psiVendorSN        AS VendorSN
            FROM cammes.Container c
                INNER JOIN cammes.CurrentStatus  cs
                    ON  cs.CurrentStatusId =   c.CurrentStatusId
                INNER JOIN cammes.container      c1
                    ON  c1.ContainerId     =  cs.psiCarrierId
                INNER JOIN cammes.CurrentStatus cs1
                    ON cs1.CurrentStatusId =  c1.CurrentStatusId
                LEFT JOIN cammes.Location        l
                    ON   l.LocationId      = cs1.LocationId
                INNER JOIN cammes.Product         p
                    ON   p.ProductId       =   C.ProductId
                INNER JOIN cammes.ProductBase    pb
                    ON  pb.ProductBaseId   =   p.ProductBaseId
            WHERE c1.ContainerName IN %s
            ORDER BY CarrierID ASC, Slot ASC;
            """
    return query


def get_locations_from_mes() -> list[str]:
    locations = []
    query = """
            SELECT DISTINCT
              LocationName
            FROM cammes.Location
            WHERE LocationName not like 'X-%'
            """
    results = execute_mes_query(query)
    locations = [r["LocationName"] for r in results] if results else []
    return locations


def get_printers_from_mes() -> list[str]:
    printers = []
    query = """
            SELECT DISTINCT PrintQueueName
            FROM cammes.printqueue
            WHERE PrintQueueName not like 'X-%'
            """
    results = execute_mes_query(query)
    printers = [r["PrintQueueName"] for r in results]
    return printers


def get_resources_from_mes() -> list[str]:
    locations = []
    query = """
            SELECT DISTINCT
              RS.ResourceName as ResourceName
            FROM cammes.ResourceDef RS
            WHERE RS.ResourceName not like 'X-%'
            """
    results = execute_mes_query(query)
    locations = [r["ResourceName"] for r in results]
    return locations


def wafer_details_without_carrier_query() -> str:
    query = """
            SELECT
                c.ContainerName AS WaferID,
                cs.psiCarrierPosition AS Slot,
                c.psiVendorName AS Fab,
                pb.ProductName AS Product,
                c.psiVendorLotId AS VendorLotId,
                c.psiVendorSN AS VendorSN
            FROM cammes.Container c
            INNER JOIN cammes.CurrentStatus cs
                ON cs.CurrentStatusId=c.CurrentStatusId
            INNER JOIN cammes.Product p
                ON p.ProductId=C.ProductId
            INNER JOIN cammes.ProductBase pb
                ON pb.ProductBaseId=p.ProductBaseId
            WHERE c.ContainerName IN %s
            ORDER BY Slot
            """
    return query


def get_subassembly_definitions_items_to_update() -> dict:
    query = """
            SELECT DISTINCT
              A.MfgOrderName name,
              A.Description description,
              BB.BOMName bom_name,
              B.Description bom_description,
              D.LastChangeDate mes_last_changed_date
            FROM MfgOrder A
            LEFT JOIN Product P ON P.ProductId = A.ProductId OR p.ProductBaseId = A.ProductBaseId
            LEFT JOIN ProductBase PB on PB.ProductBaseId=P.ProductBaseId
            LEFT JOIN BOM B ON B.BOMId=P.BOMId OR B.BOMBaseId=P.BOMBaseId
            LEFT JOIN BOMBase BB on BB.BOMBaseId=B.BOMBaseId
            LEFT JOIN Cammes.ChangeStatus D on D.ChangeStatusId = A.ChangeStatusId
            WHERE D.LastChangeDate BETWEEN DATEADD(day, -7, GETDATE()) AND GETDATE()
            """
    return execute_mes_query(query)


def get_subassembly_definition_product_and_subdie_mes_chipid(
    subassembly_definition_name: str,
) -> dict:
    query = """
            Select
            PB1.ProductName,
            PML.ReferenceDesignator as SubdieID
            from cammes.MfgOrder M
            LEFT join cammes.Product P on p.ProductId=m.ProductId OR p.ProductBaseId=m.ProductBaseId
            LEFT join cammes.BOM B on b.BOMId=p.BOMId OR b.BOMBaseId=p.BOMBaseId
            LEFT join cammes.BOMBase BB on b.BOMBaseId=bb.BOMBaseId
            LEFT join cammes.ProductMaterialListItem PML on pml.BOMId=b.BOMId
            LEFT join cammes.Product P1 on p1.ProductId=pml.ProductId OR p1.ProductBaseId=pml.ProductBaseId
            LEFT join cammes.ProductBase PB1 on pb1.ProductBaseId=p1.ProductBaseId
            LEFT join cammes.ProductType PT1 on pt1.ProductTypeId=p1.ProductTypeId
            where PT1.ProductTypeName = 'Chip' and M.MfgOrderName = %s
            """
    return execute_mes_query(query, (subassembly_definition_name,))


def wafer_tracking_info_query(
    show_vendor_received_wafers_flag: str,
    show_shipped_wafers_flag: str,
    show_received_wafers_flag: str,
) -> str:
    query = """
            Select
                TxnDate,
                txnServiceName,
                e.ContainerName AS WaferName,
                e.psiShipDate AS ShipDate,
                e.psiWaferReceiveDate AS ReceiveDate,
                e.psiVendorLotID AS VendorLotID,
                e.psiVendorSN as VendorSN,
                e.psiDescription AS LotDesc,
                e.psiRequestId AS TestRequestID,
                e.psiRequestor,
                e.psiVendorName AS Fab,
                e.psiTrackingId as TrackingID,
                CASE e.Status
                    WHEN 1 THEN 'Active'
                    WHEN 2 THEN 'Closed'
                    WHEN 3 THEN 'Shipped'
                    WHEN 4 THEN 'Issued'
                    ELSE CONCAT( 'Undefined Status = ', e.Status)
                    END AS Status,
                g.ProductName AS productName,
                j.LocationName
            from cammes.HistoryMainline c
            join cammes.Container e ON e.ContainerId = c.ContainerId
            left join cammes.Product f ON f.ProductId = c.ProductId
            join cammes.ProductBase g ON g.ProductBaseId = f.ProductBaseId
            join cammes.CurrentStatus i ON i.CurrentStatusId = e.CurrentStatusId
            left join cammes.Location j ON j.LocationId = i.LocationId
            where txndate BETWEEN %s AND %s
    """
    if show_vendor_received_wafers_flag == "y" or show_shipped_wafers_flag == "y" or show_received_wafers_flag == "y":
        query += "AND TxnServiceName IN ("

        flags = []
        if show_vendor_received_wafers_flag == "y":
            flags.append("'Start'")
        if show_shipped_wafers_flag == "y":
            flags.append("'Ship'")
        if show_received_wafers_flag == "y":
            flags.append("'psiReceiveWafer'")

        query += ",".join(flags)
        query += ")"

    query += """
            AND e.ContainerName NOT Like 'BR-%'
            AND e.ContainerName NOT Like 'Carrier-%'
            AND e.ContainerName NOT Like 'Gelpack-%'
            AND e.ContainerName NOT Like 'GelPack-%'
            AND e.ContainerName NOT Like 'Tray-%'
            AND e.ContainerName NOT Like 'X-%'
            ORDER BY TxnDate DESC
    """

    return query


def get_wip_report_data(test_request_ids: tuple) -> dict:
    if not test_request_ids:
        return []
    query = """
                SELECT * FROM (
                    SELECT Test_Request_ID as test_request_id,
                        Testability_Status,
                        CASE WHEN Testability_Status = 'TESTABLE'
                            THEN COALESCE(MIN( Hrs_Here ), 'Long Time Ago') ELSE NULL END AS hours_here,
                        mes_current_step
                    FROM (
                            SELECT T1.TestRequest AS Test_Request_ID,
                                T1.psiMaterial,
                                T1.Material_Receive_Date,
                                T1.psiWaferReceiveDate,
                                CASE
                                    WHEN MAX(T1.status) OVER (PARTITION BY T1.TestRequest) = 1
                                      AND ((T1.psiWaferReceiveDate IS NOT NULL) OR (T1.Material_Receive_Date IS NOT NULL)) THEN
                                        'TESTABLE'
                                    ELSE
                                        'NON-TESTABLE'
                                END AS Testability_Status,
                                T1.STATUS AS Status,
                                CASE
                                    WHEN T1.psiWaferReceiveDate IS NOT NULL THEN
                                        CAST(DATEDIFF(HOUR, T1.psiWaferReceiveDate, getdate()) AS VARCHAR)
                                    WHEN T1.Material_Receive_Date IS NOT NULL THEN
                                        CAST(DATEDIFF(HOUR, T1.Material_Receive_Date, getdate()) AS VARCHAR)
                                    ELSE NULL
                                END AS Hrs_Here,
                                T1.mes_current_step AS mes_current_step
                            FROM
                            (
                                SELECT
                                    A.Wafer_ID,
                                    A.RowNum,
                                    A.STATUS,
                                    CASE WHEN A.Material_Receive_Date IS NOT NULL
                                        THEN MAX(A.Material_Receive_Date)OVER (
                                        partition BY A.TestRequest
                                        ORDER BY A.status DESC)
                                    END AS Material_Receive_Date,
                                    A.TestRequest,
                                    A.psiMaterial,
                                    A.psiwaferreceivedate,
                                    A.mes_current_step
                                FROM
                                    (SELECT wlh.containername AS 'Wafer_ID',
                                        Row_number() OVER
                                            ( partition BY PTO.psitestrequestname
                                            ORDER BY wlh.status DESC ) AS RowNum,
                                        wlh.status,
                                        Max(CASE WHEN ua.userattributename = 'ReceivedMaterialTime' THEN
                                                ua.attributevalue
                                            END) AS Material_Receive_Date,
                                        PTO.psitestrequestname AS TestRequest,
                                        trd.psimaterial,
                                        CASE WHEN WLH.psiwaferreceivedate IS NOT NULL
                                            THEN MAX(wlh.psiwaferreceivedate)OVER (
                                            partition BY PTO.psitestrequestname
                                            ORDER BY wlh.status DESC)
                                        END AS psiwaferreceivedate,
                                        CASE WHEN PH.psiMaskHubStatusName IS NULL AND PTO.psiTestRequestStatusStr IS NOT NULL
                                             THEN PTO.psiTestRequestStatusStr
                                             WHEN PH.psiMaskHubStatusName IS NOT NULL
                                             THEN PH.psiMaskHubStatusName
                                             WHEN PH.psiMaskHubStatusName IS NULL AND PTO.psiTestRequestStatusStr IS NULL
                                             THEN ''
                                        END AS mes_current_step
                                    FROM [cammes].[container] wlh
                                        INNER JOIN [cammes].psitestrequestdetails trd ON trd.psimaterial = wlh.containername
                                        INNER JOIN [cammes].psitestrequest PTO ON PTO.psitestrequestid = trd.parentid
                                        INNER JOIN cammes.userattribute UA ON UA.parentid = wlh.containerid
                                        LEFT JOIN  [cammes].psiMaskHubStatus PH on PH.PsiMaskHubStatusId=PTO.psiMaskHubStatusId
                                    WHERE  PTO.psitestrequestname IN %s
                                    GROUP BY wlh.containername,
                                        PTO.psitestrequestname,
                                        trd.psimaterial,
                                        wlh.psiwaferreceivedate,
                                        wlh.status,
                                        PH.psiMaskHubStatusName,
                                        PTO.psiTestRequestStatusStr) AS A
                                ) T1
                        ) B
                    GROUP BY Test_Request_ID,
                        Testability_Status,
                        mes_current_step) Query
    """

    return execute_mes_query(
        query,
        (test_request_ids,),
    )


def pqf_wafer_all_details_query() -> str:
    query = """
            SELECT
                c.ContainerName AS ContainerName,
                l.LocationName AS ContainerLocation,
                c1.ContainerName AS CarrierID,
                l1.LocationName AS CarrierLocation,
                wb.WorkflowName AS 'Workflow',
                ws.WorkflowStepName AS 'Current Step',
                ns.WorkflowStepName as 'Next Step',
               CASE cs.InProcess
                 WHEN 0 THEN 'Not Moved In'
                 WHEN 1 THEN 'Moved In'
                 END AS MoveStatus,
                CASE C.Status
                    WHEN 1 THEN 'Active'
                    WHEN 2 THEN 'Closed'
                    WHEN 3 THEN 'Shipped'
                    WHEN 4 THEN 'Issued'
                    ELSE CONCAT( 'Undefined Value = ', C.Status)
                    END AS Status,
                cs.psiCarrierPosition AS Slot,
                c.psiVendorName AS Fab,
                pb.ProductName AS Product,
                c.psiVendorLotId AS VendorLotId,
                c.psiVendorSN AS VendorSN
            FROM cammes.Container c
            INNER JOIN cammes.CurrentStatus cs
                ON cs.CurrentStatusId=c.CurrentStatusId
            LEFT JOIN cammes.container c1
                ON c1.ContainerId = cs.psiCarrierId
            LEFT JOIN cammes.Location l
                ON l.LocationId=cs.LocationId
            LEFT JOIN cammes.CurrentStatus cs1
                ON (
                    cs1.CurrentStatusId=c1.CurrentStatusId OR
                    c1.psiGelpackId=c1.ContainerId or c1.psiTrayId=c1.ContainerId
                )
            LEFT JOIN cammes.[Location] L1
                ON L1.LocationId=cs1.LocationId
            LEFT JOIN cammes.WorkflowStep ws
                ON ws.WorkflowStepId=cs.WorkflowStepId
            LEFT JOIN cammes.Workflow w
                ON ws.WorkflowId=w.WorkflowId
            LEFT JOIN cammes.WorkflowBase wb
                ON w.WorkflowBaseId = wb.WorkflowBaseId
            LEFT JOIN cammes.WorkflowStep ns
                ON ws.WorkflowId = ns.WorkflowId
                  AND ws.Sequence = ns.Sequence - 1
            INNER JOIN cammes.Product p
                ON p.ProductId=C.ProductId
            INNER JOIN cammes.ProductBase pb
                ON pb.ProductBaseId=p.ProductBaseId
            WHERE c.ContainerName IN %s
            ORDER BY CarrierID, Slot
            """
    return query


def get_resource_status_codes() -> str:
    query = """
            SELECT
                reason.ResourceStatusCodeGroupName,
                reason.ResourceState,
                reason.ResourceStatusCodeName,
                reason.StatusReasonName,
                errCode.ResourceStatusErrorCode,
                errcode.ErrorCodeGroup
            FROM (
                SELECT DISTINCT
                    RSCG.EntryType,
                    RSCG.ResourceStatusCodeGroupName,
                    RSC.ResourceState,
                    RSC.ResourceStatusCodeName,
                    RSR.ResourceStatusReasonName AS StatusReasonName
                FROM cammes.ResourceStatusModel RSM
                LEFT JOIN cammes.ResourceStatusDiagram RSD
                    ON RSD.ResourceStatusModelId = RSM.ResourceStatusModelId
                LEFT JOIN cammes.ResourceStatusCodeGroup RSCG
                    ON RSCG.ResourceStatusCodeGroupId = RSD.ToStatusCodesId
                LEFT JOIN cammes.ResStatusCodeGroupEntries RCGE
                    ON RCGE.ResourceStatusCodeGroupId = RSCG.ResourceStatusCodeGroupId
                LEFT JOIN cammes.ResourceStatusCode RSC
                    ON RSC.ResourceStatusCodeId = RCGE.EntriesId
                LEFT JOIN cammes.ProductionStatus PS WITH (NOLOCK)
                    ON PS.StatusId = RSC.ResourceStatusCodeId
                LEFT JOIN cammes.ResourceStatusReason RSR WITH (NOLOCK)
                    ON (PS.ReasonId = RSR.ResourceStatusReasonId
                        OR RSR.ResourceStatusReasonId IS NOT NULL)
                    ) AS reason
            LEFT JOIN (
                SELECT DISTINCT
                    ec.psi_ErrorCodeName AS ResourceStatusErrorCode,
                    RSR.ResourceStatusReasonName,
                    ecg.psi_ErrorCodeGroupName as ErrorCodeGroup
                FROM cammes.ResourceStatusReason RSR
                LEFT JOIN cammes.psi_ErrorCodeGroup ECG ON ECG.psi_ErrorCodeGroupId = RSR.psi_ErrorCodeGroupId
                LEFT JOIN cammes.psi_ErrorCodeGroupEntries ECGE ON ECGE.psi_ErrorCodeGroupId = ECG.psi_ErrorCodeGroupId
                LEFT JOIN cammes.psi_ErrorCode EC ON EC.psi_ErrorCodeId = ECGE.EntriesId
            ) AS errCode ON reason.StatusReasonName = errCode.ResourceStatusReasonName and reason.StatusReasonName like 'ENG%'
            ORDER BY reason.StatusReasonName
            """
    return query


def _connect_to_mes():
    if (
        not current_app.config.get("MES_DB_HOST")
        or not current_app.config.get("MES_DB_USER")
        or not current_app.config.get("MES_DB_PSW")
        or not current_app.config.get("MES_DB_NAME")
    ):
        return None
    try:
        import pymssql

        conn = pymssql.connect(
            host=current_app.config.get("MES_DB_HOST"),
            user=current_app.config.get("MES_DB_USER"),
            password=current_app.config.get("MES_DB_PSW"),
            database=current_app.config.get("MES_DB_NAME"),
        )
        return conn
    except Exception:
        current_app.logger.info("Could not connect to MES database.")
        return None


def execute_mes_query(query, values=None):
    results = None
    conn = _connect_to_mes()

    if conn:
        with conn.cursor(as_dict=True) as cur:
            if values and values != ((),):
                cur.execute(query, values)
            else:
                cur.execute(query)
            results = cur.fetchall()
    return results
