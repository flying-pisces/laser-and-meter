from email.headerregistry import Address

from maskhub import models
from maskhub.core import mail
from maskhub.entities.test_request.enums import TestRequestStatus


# Ideally, these would be PDLs that IT helps to maintain but, for now we are hardcoding users to contact
ONKAR_PURANIK_ADDRESS = Address("Onkar Puranik", addr_spec="opuranik@psiquantum.com")
MES_IMPORT_CONTACTS = (ONKAR_PURANIK_ADDRESS,)
OPERATIONS_CONTACTS = (ONKAR_PURANIK_ADDRESS,)
TEST_CONTACTS = ()


def on_submit(test_request: models.TestRequest):
    models.db.session.add(
        models.TestRequestStatusChange(
            test_request=test_request,
            user=test_request.requestor,
            status=test_request.status,
        )
    )
    models.db.session.commit()

    message = mail.build_email(
        f"TestRequest #{test_request.id} Submitted",
        (
            *MES_IMPORT_CONTACTS,
            mail.get_address(test_request.requestor),
        ),
        "test_request/email_created.html",
        {
            "test_request": test_request,
            "main_mes_import_contact": MES_IMPORT_CONTACTS[0],
            "main_test_contact": TEST_CONTACTS[0] if len(TEST_CONTACTS) > 0 else None,
        },
    )

    mail.send_email(message)


def on_status_change(test_request: models.TestRequest, current_user: models.MaskhubUser):
    status = TestRequestStatus[test_request.status]

    models.db.session.add(models.TestRequestStatusChange(test_request=test_request, user=current_user, status=status.name))
    models.db.session.commit()

    message = mail.build_email(
        f"TestRequest #{test_request.id} Status: {status.value}",
        _get_contacts(test_request),
        "test_request/email_status_changed.html",
        {
            "test_request": test_request,
            "status": status.value,
            "current_user": current_user,
        },
    )

    mail.send_email(message)


def _get_contacts(test_request: models.TestRequest):
    contacts = [mail.get_address(test_request.requestor)]

    if test_request.test_contact:
        contacts.append(mail.get_address(test_request.test_contact))
    else:
        contacts.extend(TEST_CONTACTS)

    if test_request.operations_contact:
        contacts.append(mail.get_address(test_request.operations_contact))
    else:
        contacts.extend(OPERATIONS_CONTACTS)

    return tuple(contacts)
